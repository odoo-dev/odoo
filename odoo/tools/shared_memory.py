# Part of Odoo. See LICENSE file for full copyright and licensing details.
from __future__ import annotations

import hashlib
import hmac
import logging
import marshal
import mmap
import os
import re
import struct

_logger = logging.getLogger(__name__)

HEADER = struct.Struct('=QQQ')      # written, slots, resized
WRITTEN = struct.Struct('=Q')       # 0, absolute position of the next value in the ring
SLOTS = struct.Struct('=Q')         # 8, number of hashtable slots
RESIZED = struct.Struct('=Q')       # 16, 0, then the slots of the old hashtable while it is read, then slots
HEADER_SIZE = HEADER.size

HASHTABLE_SLOT = struct.Struct('=20sIQ32s')     # key hash, len, pos, signature: 64 bytes, one cache line
SIGNED = struct.Struct('=20sIQ')                # the part of the slot signed with the value
SLOT_SIZE = HASHTABLE_SLOT.size
HASH_SIZE = 20
PROBES = 3                      # number of candidate slots of a key, for the collisions

SLOTS_PER_VALUE = 2.6           # 3 candidate slots: ~1 % of the alive values lost
MAX_INDEX_RATIO = 0.5           # the hashtable takes at most half of the mapping
MIN_GROWTH = 1.25               # do not resize for a few slots
DEFAULT_HASHTABLE_SIZE = 0.05   # initial size of the hashtable, ratio of the mapping
MAX_VALUE_RATIO = 10            # a value takes at most a tenth of the ring


class SharedMemory:
    """
    Memory shared by the processes of a prefork server, for the ormcache
    (``api.ormcache(..., shared=True)``).

    One anonymous shared mapping per cache, created before forking the workers;
    ``--shared-memory=templates:64,stable:8`` gives its size in MB. The hashtable
    starts at 5% of the mapping and resizes itself once::

        +-----------+---------+---------+-----------+
        | key hash  | len     | pos     | signature |
        | 20 bytes  | 4 bytes | 8 bytes | 32 bytes  |
        | 20s       | I       | Q       | 32s       |
        +-----------+---------+---------+-----------+

        +--------+-----------------+-----------------------------------------+
        | header | hashtable 5%    | value 1 |                               |
        | header | hashtable 5%    | value 1 | value 2 | value 3 | ...       |
        | header | hashtable (resized)          | value 6 | ue 3 | ...      |
        +--------+-----------------------------------------------------------+
                                                ^ ring start = total size - ring size

    - header: ``written``, the absolute write position in the ring (bytes
      written since the creation, from 1, never wraps), the number of slots,
      and ``resized``: 0 before the resizing, then the number of slots of the
      old hashtable while its values are recovered, then the number of slots.
    - ring: a value goes at ``ring start + pos % ring size``; a value never
      crosses the end of the ring, the writing goes back to its start and
      overwrites the oldest values.
    - slot (64 bytes, one cache line): ``key hash (20) | len (4) | pos (8) |
      signature (32)``; the signature is a HMAC of the first 32 bytes and the
      value with a secret never written in the shared memory, pos is
      ``written`` at write time.

    A slot is alive when ``written - ring size <= pos`` and ``pos + len <=
    written``. An insert takes the first candidate slot that has the same key
    or is not alive, else the oldest one. A lookup returns the value only if
    the key hash matches and the signature checks on a copy of it; else it
    tries the next candidate.

    The first time an alive slot gets replaced or the ring is full, the
    hashtable grows over the start of the ring, sized from the average size of
    the alive values. Until the writing reaches the end of the new ring, a
    lookup that misses in the new hashtable tries the old one, with the old
    layout: the values not overwritten yet (by the new slots or values) are
    recovered, the others fail the signature.

    No lock: every race (concurrent or late writes) ends in a signature
    mismatch, i.e. a miss.
    """

    def __init__(self, size: int):
        self.size = size  # from --shared-memory config
        self.buffer = mmap.mmap(-1, size)  # anonymous and MAP_SHARED: inherited by the forked processes
        slots = int(size * DEFAULT_HASHTABLE_SIZE) // SLOT_SIZE
        HEADER.pack_into(self.buffer, 0, 1, slots, 0)
        # in the memory of the processes only, never in the shared memory
        self.__secret = os.urandom(32)

    def _layout(self) -> tuple[int, int, int, int]:
        """ Return ``written, slots, resized, ring size``. """
        written, slots, resized = HEADER.unpack_from(self.buffer, 0)
        return written, slots, resized, self._ring_size(slots)

    def _ring_size(self, slots: int) -> int:
        return self.size - HEADER_SIZE - slots * SLOT_SIZE

    @staticmethod
    def _hash(key) -> bytes:
        """ The hash of the ``repr`` of ``key``, which identifies it in the slots. """
        rkey = repr(key)
        if ' at 0x' in rkey:
            raise TypeError(f"shared memory: the repr of the key is not stable between processes: {rkey}")
        return hashlib.sha256(rkey.encode()).digest()[:HASH_SIZE]

    @staticmethod
    def _slots(key_hash: bytes, slots: int):
        """ The offsets of the candidate slots of a key. """
        return [
            HEADER_SIZE + SLOT_SIZE * (int.from_bytes(key_hash[4 * i:4 * i + 4]) % slots)
            for i in range(PROBES)
        ]

    @staticmethod
    def _alive(length: int, pos: int, written: int, ring_size: int) -> bool:
        """ Whether the value of a slot is still in the ring (not overwritten). """
        return (
            pos and written - ring_size <= pos and pos + length <= written
            and length <= ring_size // MAX_VALUE_RATIO
            and pos % ring_size + length <= ring_size
        )

    def resize_hashtable(self) -> None:
        """ Called once by set__(), when it replaces an alive slot or the ring
        is full for the first time. """
        written, slots, resized, ring_size = self._layout()
        if resized:
            return  # done by another process

        # average size of the values: from the alive slots, no counter needed
        with memoryview(self.buffer)[HEADER_SIZE:HEADER_SIZE + slots * SLOT_SIZE] as view:
            lens = [length for _hash, length, pos, _sign in HASHTABLE_SLOT.iter_unpack(view)
                    if self._alive(length, pos, written, ring_size)]
        avg = sum(lens) / len(lens) if lens else 0

        # slots = k * values in the ring, the ring being what the slots leave:
        #   slots = k * (total - header - slots * 64) / avg
        space = self.size - HEADER_SIZE
        new_slots = min(
            int(SLOTS_PER_VALUE * space / (avg + SLOTS_PER_VALUE * SLOT_SIZE)),
            int(space * MAX_INDEX_RATIO) // SLOT_SIZE,
        )
        if new_slots < slots * MIN_GROWTH:
            RESIZED.pack_into(self.buffer, 16, slots)
            return  # too small a change

        # publish the old hashtable first, then the new one: the slots and the
        # values read with the wrong layout fail the signature (the bytes of
        # the ring now in the hashtable too, no need to zero it)
        RESIZED.pack_into(self.buffer, 16, slots)
        SLOTS.pack_into(self.buffer, 8, new_slots)

        _logger.info("shared memory: hashtable %d -> %d slots (avg value %d bytes)", slots, new_slots, avg)

    def get(self, key):
        """ Return the value of ``key``, or raise ``KeyError``. Raise
        ``TypeError`` if the key can not be shared. """
        key_hash = self._hash(key)
        written, slots, resized = HEADER.unpack_from(self.buffer, 0)
        try:
            return self._get(key_hash, written, slots)
        except KeyError:
            if resized and resized != slots:
                # the values of the old hashtable, until the new ring did a turn
                try:
                    return self._get(key_hash, written, resized)
                except KeyError:
                    pass
            raise KeyError(key) from None

    def _get(self, key_hash: bytes, written: int, slots: int):
        buffer = self.buffer
        ring_size = self._ring_size(slots)
        ring_start = self.size - ring_size

        for slot in self._slots(key_hash, slots):
            slot_hash, length, pos, sign = HASHTABLE_SLOT.unpack_from(buffer, slot)
            if slot_hash != key_hash or not self._alive(length, pos, written, ring_size):
                continue  # other key, old or not a value: do not copy it
            at = ring_start + pos % ring_size
            # copy before checking: the checked bytes are the returned ones
            data = buffer[at:at + length]
            if hmac.compare_digest(self.sign__(slot_hash, length, pos, data), sign):
                return marshal.loads(data)
            # being written, overwritten, or not written by set__()
        raise KeyError(key_hash)

    def set__(self, key, value) -> None:
        """ Write ``value`` for ``key``; a value larger than a tenth of the
        ring is ignored. Raise ``TypeError`` if the key or the value can not
        be shared. """
        key_hash = self._hash(key)
        try:
            data = marshal.dumps(value)
        except ValueError as e:
            raise TypeError(f"shared memory: the value is not marshallable: {e}") from None

        buffer = self.buffer
        written, slots, resized, ring_size = self._layout()
        length = len(data)
        if length > ring_size // MAX_VALUE_RATIO:
            return

        pos = written
        if pos % ring_size + length > ring_size:
            pos += ring_size - pos % ring_size  # no room left at the end: next turn
            if resized and resized != slots:
                # the new ring did a turn: stop reading the old hashtable
                RESIZED.pack_into(buffer, 16, slots)

        candidate = None
        oldest_pos = None
        for slot in self._slots(key_hash, slots):
            slot_hash, slot_length, slot_pos, _sign = HASHTABLE_SLOT.unpack_from(buffer, slot)
            if slot_hash == key_hash or not self._alive(slot_length, slot_pos, written, ring_size):
                candidate, oldest_pos = slot, None
                break
            if oldest_pos is None or slot_pos < oldest_pos:
                oldest_pos, candidate = slot_pos, slot

        if not resized and (oldest_pos is not None or pos + length > ring_size):
            # once, when an alive slot is replaced or after the first turn: the
            # alive values give their average size
            self.resize_hashtable()
            return self.set__(key, value)

        # reserve the bytes, write the value, then its slot: the slot points to
        # a complete value
        WRITTEN.pack_into(buffer, 0, pos + length)
        at = self.size - ring_size + pos % ring_size
        buffer[at:at + length] = data
        sign = self.sign__(key_hash, length, pos, data)
        HASHTABLE_SLOT.pack_into(buffer, candidate, key_hash, length, pos, sign)

    def sign__(self, key_hash: bytes, length: int, pos: int, data: bytes) -> bytes:
        mac = hmac.new(self.__secret, SIGNED.pack(key_hash, length, pos), 'sha256')
        mac.update(data)
        return mac.digest()

    def report(self) -> str:
        written, slots, _resized, ring_size = self._layout()
        return f"{slots} slots, ring {min(written - 1, ring_size) >> 20}/{ring_size >> 20} MB"

#####################################################


_shared: dict[str, SharedMemory] | None = None


def init_shared_memory() -> None:
    """ Create the shared memory from the option ``--shared-memory``, e.g.
    ``templates:64,stable:32`` (in MB). Call it before forking the workers. """
    global _shared  # noqa: PLW0603
    from odoo.tools import config  # noqa: PLC0415
    sizes = {
        name: int(size) << 20  # MB to bytes
        for name, size in re.findall(r'([\w.]+):(\d+)', config['shared_memory'] or '')
        if int(size)
    }
    if _shared is None and sizes and not config['test_enable']:
        _shared = {name: SharedMemory(size) for name, size in sizes.items()}
        _logger.info("shared memory: %s", config['shared_memory'])


def get_shared_memory() -> dict[str, SharedMemory]:
    return _shared


def get_shared_memory_report() -> list[str]:
    return [f"{name}: {shm.report()}" for name, shm in (_shared or {}).items()]


def shared_memory_size() -> int:
    """ The size of the mappings, mapped in every process: it counts in their
    virtual memory, but it is not their own. """
    return sum(shm.size for shm in _shared.values()) if _shared else 0
