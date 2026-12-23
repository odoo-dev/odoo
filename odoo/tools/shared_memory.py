# Part of Odoo. See LICENSE file for full copyright and licensing details.
r"""
Memory shared by the processes of a prefork server, for the values of
``api.ormcache`` in the caches listed by ``--shared-memory``.

::

          ████                                                ████
        ██░░░░██                                            ██░░░░██
        ██▒▒▒▒██                                            ██▒▒▒▒██
        ████████                                            ████████
    ████        ████                                    ████        ████
  ██                ██                                ██                ██
██    ░░░░░░░░░░░░    ██      ╔══════════════╗      ██    ░░░░░░░░░░░░    ██
██  ░░████░░░░████░░  ██      ║  SHARED MEM  ║      ██  ░░████░░░░████░░  ██
██  ░░████░░░░████░░  ██◄═════╣  [0x00..FF]  ╠═════►██  ░░████░░░░████░░  ██
██  ░░████░░░░████░░  ██      ║  ▓▓▓▓▓▓▓▓▓▓  ║      ██  ░░████░░░░████░░  ██
██  ░░████░░░░████░░  ██      ╚══════════════╝      ██  ░░████░░░░████░░  ██
  ██    ░░░░░░░░    ██                                ██    ░░░░░░░░    ██
    ████        ████                                    ████        ████
      ████████████                                        ████████████
  ████  ██▓▓▓▓██  ████                                ████  ██▓▓▓▓██  ████
██░░░░████    ████░░░░██                            ██░░░░████    ████░░░░██
██▒▒▒▒██  ████  ██▒▒▒▒██                            ██▒▒▒▒██  ████  ██▒▒▒▒██
  ██████  ████  ██████                                ██████  ████  ██████
  ██░░░░▒▒████▒▒░░░░██                                ██░░░░▒▒████▒▒░░░░██
  ██░░░░▒▒████▒▒░░░░██                                ██░░░░▒▒████▒▒░░░░██
  ██▒▒▒▒██    ██▒▒▒▒██                                ██▒▒▒▒██    ██▒▒▒▒██
  ▓▓██████    ██████▓▓                                ▓▓██████    ██████▓▓

One anonymous shared mapping for all the caches, created before forking the
workers; ``--shared-memory=templates:64,stable:8`` lists the caches, the size
of the mapping is the sum of theirs, in MB. The key of a value starts with
the name of its cache. The hashtable starts at 5% of the mapping and doubles
itself, up to half of the mapping::

    +-----------+---------+---------+-----------+
    | key hash  | len     | pos     | signature |
    | 32 bytes  | 4 bytes | 8 bytes | 20 bytes  |
    | 32s       | I       | Q       | 20s       |
    +-----------+---------+---------+-----------+

    +--------+-----------------+-----------------------------------------+
    | header | hashtable 5%    | value 1 |                               |
    | header | hashtable 5%    | value 1 | value 2 | value 3 | ...       |
    | header | hashtable (resized)          | value 6 | ue 3 | ...       |
    +--------+-----------------------------------------------------------+
                                            ^ ring start = total size - ring size

- header: ``written``, the absolute write position in the ring (bytes
    written since the creation, from 1, never wraps), the number of slots,
    ``resized``: 0 before the first resizing, then the number of slots of
    the old hashtable while its values are recovered, then the number of
    slots; and ``resized_at``, the write position at the last resizing.
- ring: a value goes at ``ring start + pos % ring size``; a value never
    crosses the end of the ring, the writing goes back to its start and
    overwrites the oldest values.
- slot (64 bytes, one cache line): ``key hash (32) | len (4) | pos (8) |
    signature (20)``; the key hash is the BLAKE2b of the ``repr`` of the key,
    the signature a HMAC-SHA-256 (truncated) of that ``repr`` and the serialized
    value, with a secret never written in the shared memory; pos is
    ``written`` at write time.

A slot is alive when ``written - ring size <= pos`` and ``pos + len <=
written``. An insert takes the first candidate slot that has the same key
or is not alive, else the oldest one. A lookup returns the value only if
the key hash matches and the signature checks on a copy of it; else it
tries the next candidate.

LRU: a value read in the oldest half of the ring (``pos < written - ring
size * REFRESH_RATIO``), or from the old hashtable, is written again at the
head of the ring, so the values in use are not overwritten.

When an alive slot gets replaced, or the ring is full for the first time,
the hashtable doubles over the start of the ring, while it stays within
half of the mapping. Until the write position passes ``resized_at`` by the
size of both hashtables (``(old slots + new slots) * SLOT_SIZE``), a
lookup that misses in the new hashtable tries the old one, with the old
layout: the values not overwritten yet (by the new slots or values) are
recovered, the others fail the signature. The start of the ring taken by
the new slots is zeroed once they are published, so that its values do not
become slots; a writer that read the old layout before may still write a
value there, which the signature rejects as a slot. The next resizing waits
until the old hashtable is not read anymore.

A writer reserves its bytes of the ring with a compare-and-swap of
``written``, and a process resizes the hashtable by a compare-and-swap of
``slots`` and ``resized``. These are not atomic between the processes: two of them
may reserve the same bytes or both resize, which ends like the other races.

No lock: every other race (concurrent or late writes) ends in a signature
mismatch, i.e. a miss. The values are serialized (only the builtin
types, code objects included) and deserialized only once their signature
checks.
"""

from __future__ import annotations

import ctypes
import hashlib
import hmac
import logging
import marshal
import mmap
import os
import struct

_logger = logging.getLogger(__name__)

# header: 4 unsigned 64-bit integers
WRITTEN = 0                     # absolute position of the next value in the ring
SLOTS = 8                       # number of hashtable slots
RESIZED = 16                    # 0, then the slots of the old hashtable while it is read, then slots
RESIZED_AT = 24                 # write position at the last resizing

HASHTABLE_SLOT = struct.Struct('=32sIQ20s')     # key hash, len, pos, signature: 64 bytes, one cache line
SLOT_SIZE = HASHTABLE_SLOT.size
HASH_SIZE = 32
SIGN_SIZE = 20
PROBES = 3                      # number of candidate slots of a key, for the collisions
PROBES_STRUCT = struct.Struct(f'>{PROBES}I')  # the candidate slots, from the start of the key hash

assert SLOT_SIZE == 64, "slots must be aligned with memory"
HEADER_SIZE = SLOT_SIZE         # the 4 integers, padded to a cache line

DEFAULT_HASHTABLE_RATIO = 0.05  # initial size of the hashtable, ratio of the mapping
MAX_HASHTABLE_RATIO = 0.5       # the hashtable doubles up to half of the mapping
MAX_VALUE_RATIO = 10            # a value takes at most a tenth of the ring
REFRESH_RATIO = 0.8             # a value read in the oldest half of the ring is written again


def serialize(obj) -> bytes:
    try:
        return marshal.dumps(obj)
    except ValueError as e:
        raise TypeError(f"shared memory: the value is not serializable: {e}") from None


def deserialize(b: bytes):
    """ Deserialize a value of the shared memory: only after its signature was
    checked, as marshal is not safe against crafted data. """
    return marshal.loads(b)


class SharedMemory:

    def __init__(self, size: int):
        if size < 64 * 1024:
            raise ValueError(f"Shared memory size too small: {size}, needs 64k")
        self.size = size  # from --shared-memory config
        self.buffer = mmap.mmap(-1, size)  # anonymous and MAP_SHARED: inherited by the forked processes
        # the header
        self.written = ctypes.c_uint64.from_buffer(self.buffer, WRITTEN)
        self.slots = ctypes.c_uint64.from_buffer(self.buffer, SLOTS)
        self.resized = ctypes.c_uint64.from_buffer(self.buffer, RESIZED)
        self.resized_at = ctypes.c_uint64.from_buffer(self.buffer, RESIZED_AT)
        self.written.value = 1
        self.slots.value = int(size * DEFAULT_HASHTABLE_RATIO) // SLOT_SIZE
        self.resized.value = 0
        self.resized_at.value = 0
        # the HMAC of the signatures, keyed with a secret: in the memory of the
        # processes only, never in the shared memory; copied for each
        # signature, without computing the key again
        self.__mac = hmac.new(os.urandom(32), digestmod='sha256')

    def _ring_size(self, slots: int) -> int:
        return self.size - HEADER_SIZE - slots * SLOT_SIZE

    @staticmethod
    def _hash(key) -> tuple[bytes, bytes]:
        """ The hash of the ``repr`` of ``key``, which identifies it in the slots.

        :returns: the ``repr`` of the key, and its 32-byte hash
        """
        rkey = repr(key).encode()
        if b' at 0x' in rkey:
            raise TypeError(f"shared memory: the repr of the key is not stable between processes: {rkey}")
        return rkey, hashlib.blake2b(rkey, digest_size=HASH_SIZE).digest()

    def _can_resize(self, slots: int, resized: int) -> bool:
        """ Whether the hashtable of ``slots`` slots can double: not being
        resized, and within half of the mapping once doubled. """
        return resized in (0, slots) and 2 * slots * SLOT_SIZE <= self.size * MAX_HASHTABLE_RATIO

    def _resize_hashtable(self, slots: int) -> None:
        """ Called by _set__(), when it replaces an alive slot or the ring is
        full for the first time: double the hashtable of ``slots`` slots. """
        resized = self.resized.value
        if self.slots.value != slots or not self._can_resize(slots, resized):
            return  # done by another process
        new_slots = slots * 2
        written = self.written.value
        # publish the old hashtable first, then the new one: the slots and the
        # values read with the wrong layout fail the signature
        if self.resized.value != resized or self.slots.value != slots:
            return  # done by another process meanwhile
        self.resized_at.value = written
        self.resized.value = slots
        self.slots.value = new_slots
        # zero the start of the ring taken by the new slots, after publishing
        # them: the writers of the old layout do not write there anymore, and
        # its values do not become slots (a slot written meanwhile is lost)
        buffer = self.buffer
        end = HEADER_SIZE + new_slots * SLOT_SIZE
        ZERO_CHUNK = bytes(1 << 20)     # zeroes, to clear the ring taken by the hashtable
        for start in range(HEADER_SIZE + slots * SLOT_SIZE, end, len(ZERO_CHUNK)):
            size = min(len(ZERO_CHUNK), end - start)
            buffer[start:start + size] = ZERO_CHUNK[:size]

        _logger.info("shared memory: hashtable %d -> %d slots", slots, new_slots)

    def get__(self, key):
        """ Return the value of ``key``, or raise ``KeyError``. Raise
        ``TypeError`` if the key can not be shared. """
        key_bytes, key_hash = self._hash(key)
        written = self.written.value
        slots = self.slots.value
        found = self._get__(key_bytes, key_hash, written, slots)
        if found is not None:
            data, sign, pos = found
            refresh = pos < written - self._ring_size(slots) * REFRESH_RATIO
        else:
            resized = self.resized.value
            if resized and resized != slots:
                # the values of the old hashtable, while it is read (see _set__)
                found = self._get__(key_bytes, key_hash, written, resized)
            if found is None:
                raise KeyError(key)
            data, sign, pos = found
            refresh = True  # lost once the old hashtable is not read anymore
        if refresh:
            # LRU: the value is in use, write it again before it gets overwritten
            self._set__(key_hash, data, sign, pos)
        return deserialize(data)

    def _get__(self, key_bytes: bytes, key_hash: bytes, written: int, slots: int) -> tuple[bytes, bytes, int] | None:
        """ Return ``data, sign, pos`` of the value of ``key_hash`` in the
        hashtable of ``slots`` slots, or ``None``. """
        buffer = self.buffer
        ring_size = self._ring_size(slots)
        ring_start = self.size - ring_size
        max_length = ring_size // MAX_VALUE_RATIO

        # the candidate slots of the key
        for probe in PROBES_STRUCT.unpack_from(key_hash):
            slot = HEADER_SIZE + SLOT_SIZE * (probe % slots)
            slot_hash, length, pos, sign = HASHTABLE_SLOT.unpack_from(buffer, slot)
            if slot_hash != key_hash or not (
                # alive: still in the ring, not overwritten
                pos and written - ring_size <= pos and pos + length <= written
                and length <= max_length and pos % ring_size + length <= ring_size
            ):
                continue  # other key, old or not a value: do not copy it
            at = ring_start + pos % ring_size
            # copy before checking: the checked bytes are the returned ones
            data = buffer[at:at + length]
            mac = self.__mac.copy()
            mac.update(key_bytes)
            mac.update(data)
            if hmac.compare_digest(mac.digest()[:SIGN_SIZE], sign):
                return data, sign, pos
            # being written, overwritten, or not written by set__()
        return None

    def set__(self, key, value) -> None:
        """ Write ``value`` for ``key``; a value larger than a tenth of the
        ring is ignored. Raise ``TypeError`` if the key or the value can not
        be shared. """
        key_bytes, key_hash = self._hash(key)
        data = serialize(value)
        mac = self.__mac.copy()
        mac.update(key_bytes)
        mac.update(data)
        self._set__(key_hash, data, mac.digest()[:SIGN_SIZE])

    def _set__(self, key_hash: bytes, data: bytes, sign: bytes, stale_pos: int = 0) -> None:
        """ Write ``data`` for ``key_hash``. ``sign`` is its signature, if
        known. A refresh gives ``stale_pos``, the position of the value read:
        the same value at another position is not written again. """
        buffer = self.buffer
        slots = self.slots.value
        ring_size = self._ring_size(slots)
        length = len(data)
        max_length = ring_size // MAX_VALUE_RATIO
        if length > max_length:
            return

        written = self.written.value
        candidate = None
        oldest_pos = None
        # the candidate slots of the key
        for probe in PROBES_STRUCT.unpack_from(key_hash):
            slot = HEADER_SIZE + SLOT_SIZE * (probe % slots)
            slot_hash, slot_length, slot_pos, slot_sign = HASHTABLE_SLOT.unpack_from(buffer, slot)
            if not (
                # alive: still in the ring, not overwritten
                slot_pos and written - ring_size <= slot_pos and slot_pos + slot_length <= written
                and slot_length <= max_length and slot_pos % ring_size + slot_length <= ring_size
            ):
                # not alive: overwrite it
                candidate, oldest_pos = slot, None
                break
            if slot_hash == key_hash:
                if sign == slot_sign and slot_pos != stale_pos:
                    # same value (e.g. computed or refreshed by several
                    # workers at once): do not write it again
                    return
                # same key, other value: overwrite it
                candidate, oldest_pos = slot, None
                break
            if oldest_pos is None or slot_pos < oldest_pos:
                oldest_pos, candidate = slot_pos, slot

        resized = self.resized.value
        if self._can_resize(slots, resized) and (
            oldest_pos is not None or (not resized and written + length > ring_size)
        ):
            # an alive slot is replaced, or the end of the first turn
            self._resize_hashtable(slots)
            return self._set__(key_hash, data, sign, stale_pos)

        # reserve the bytes, write the value, then its slot: the slot points to
        # a complete value
        while True:
            if written % ring_size + length > ring_size:
                pos = written - written % ring_size + ring_size  # no room left at the end: next turn
            else:
                pos = written
            current = self.written.value
            if current == written:
                self.written.value = pos + length
                break
            written = current  # reserved by another process meanwhile
        if resized and resized != slots and pos > self.resized_at.value + (resized + slots) * SLOT_SIZE:
            # far enough from the resizing: stop reading the old hashtable
            self.resized.value = slots
        at = self.size - ring_size + pos % ring_size
        buffer[at:at + length] = data
        HASHTABLE_SLOT.pack_into(buffer, candidate, key_hash, length, pos, sign)

    def report(self) -> str:
        written = self.written.value
        slots = self.slots.value
        ring_size = self._ring_size(slots)
        return f"{slots} slots, ring {min(written - 1, ring_size) >> 20}/{ring_size >> 20} MB, {written // ring_size} cycles"

#####################################################


_shared: SharedMemory | None = None
_shared_caches: frozenset[str] = frozenset()


def init_shared_memory(sizes: dict[str, int]) -> None:
    """ Create the memory shared by the caches of ``sizes`` (in bytes), before
    forking the workers: a single mapping, of the sum of their sizes. """
    global _shared, _shared_caches  # noqa: PLW0603
    sizes = {name: size for name, size in sizes.items() if size > 0}
    if sizes:
        _shared = SharedMemory(sum(sizes.values()))
        _shared_caches = frozenset(sizes)


def get_shared_memory(cache_name: str) -> SharedMemory | None:
    """ The shared memory, if the cache ``cache_name`` uses it. """
    return _shared if cache_name in _shared_caches else None


def shared_memory_size() -> int:
    """ The size of the mapping, mapped in every process: it counts in their
    virtual memory, but it is not their own. """
    return _shared.size if _shared is not None else 0
