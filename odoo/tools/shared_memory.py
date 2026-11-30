# Part of Odoo. See LICENSE file for full copyright and licensing details.
""" Memory shared by the processes of a prefork server, for the ormcache
(``api.ormcache(..., shared=True)``).

There is one anonymous shared mapping per cache name, of the size given by the
option ``--shared-memory``. The prefork server creates them before forking the
workers, which inherit them; the kernel frees them with the last process.

Layout of a mapping::

    +----------+------------------------+--------------------------------+
    | position | slots                  | ring of entries                |
    | 8 bytes  | 8 bytes per 512 bytes  | mac | key hash | size | value  |
    +----------+------------------------+--------------------------------+

- the position is the offset where the next entry is written;
- the slot of a key holds the offset of its entry in the ring;
- an entry is the mac (16 bytes), the hash of the key (32 bytes), the size of
  the value (4 bytes), then the value (marshalled).

The entries are written one after the other; at the end of the ring, the
writing goes back to its start. The newest entries overwrite the oldest ones,
so the states of a database that are no longer used disappear. Two keys may
have the same slot: the last one written wins.

There is no lock: a read may see an entry being written or overwritten. Then
its mac does not match, and the lookup misses.

The key of a value is any value with a ``repr`` that is stable between the
processes (e.g. a tuple of strings and numbers). An entry holds the sha256 of
that ``repr``: a collision is not feasible.

The mac is a HMAC of the entry with a secret of the server, created before
forking the workers and never written in the shared memory. A slot may point
to bytes written in the value of another key (e.g. after the ring went over
it), and such bytes may be controlled by a user (e.g. the code of a template in
another database). The key and its hash are not secret: only the mac proves
that the entry was written by :meth:`SharedMemory.set`.
"""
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

_OFFSET = struct.Struct('Q')            # the position, and each slot
_POSITION = 0                           # the offset of the position in the mapping
_BYTES_PER_SLOT = 512                   # one slot per 512 bytes of mapping

_MAC_SIZE = 16
_SIGNED_HEADER = struct.Struct('=32sI')  # key hash, size of the value
_HEADER_SIZE = _MAC_SIZE + _SIGNED_HEADER.size

_MAX_ENTRY_RATIO = 10                   # an entry takes at most a tenth of the ring


class _Mapping:
    """ The mapping of a cache: its buffer and the offsets of its parts. """

    def __init__(self, size: int):
        self.buf = mmap.mmap(-1, size)  # anonymous and MAP_SHARED: inherited by the forked processes
        self.slots = size // _BYTES_PER_SLOT
        self.start = _OFFSET.size * (1 + self.slots)  # after the position and the slots
        self.end = size
        self.max_entry_size = (self.end - self.start) // _MAX_ENTRY_RATIO

    def slot(self, key_hash: bytes) -> int:
        """ The offset of the slot of a key. """
        return _OFFSET.size * (1 + int.from_bytes(key_hash[:8]) % self.slots)

    def read_offset(self, at: int) -> int:
        return _OFFSET.unpack_from(self.buf, at)[0]

    def write_offset(self, at: int, offset: int) -> None:
        _OFFSET.pack_into(self.buf, at, offset)


class SharedMemory:
    """ The caches, ``sizes`` is ``{cache name: size of the mapping in bytes}``.
    Create it before forking the processes that share it. """

    def __init__(self, sizes: dict[str, int]):
        self.sizes = sizes
        self.mappings = {name: _Mapping(size) for name, size in sizes.items()}
        self.maps = {name: mapping.buf for name, mapping in self.mappings.items()}
        # in the memory of the processes only, never in the shared memory
        self.__secret = os.urandom(32)

    def _mac(self, signed: bytes) -> bytes:
        return hmac.digest(self.__secret, signed, 'sha256')[:_MAC_SIZE]

    @staticmethod
    def _hash(key) -> bytes:
        """ The sha256 of the ``repr`` of ``key``, which identifies it in the entries. """
        rkey = repr(key)
        if ' at 0x' in rkey:
            raise TypeError(f"shared memory: the repr of the key is not stable between processes: {rkey}")
        return hashlib.sha256(rkey.encode()).digest()

    def get(self, name: str, key):
        """ Return the value of ``key`` in the cache ``name``, or raise
        ``KeyError``. Raise ``TypeError`` if the key can not be shared. """
        key_hash = self._hash(key)
        mapping = self.mappings[name]
        buf = mapping.buf

        offset = mapping.read_offset(mapping.slot(key_hash))
        if not mapping.start <= offset <= mapping.end - _HEADER_SIZE:
            raise KeyError(key)  # empty slot

        mac = buf[offset:offset + _MAC_SIZE]
        entry_hash, size = _SIGNED_HEADER.unpack_from(buf, offset + _MAC_SIZE)
        end = offset + _HEADER_SIZE + size
        if entry_hash != key_hash or _HEADER_SIZE + size > mapping.max_entry_size or end > mapping.end:
            raise KeyError(key)  # the entry of another key, or not an entry: do not copy it

        # copy before checking: the checked bytes are the returned ones
        signed = buf[offset + _MAC_SIZE:end]
        if not hmac.compare_digest(self._mac(signed), mac):
            raise KeyError(key)  # being written, overwritten, or not written by set()
        return marshal.loads(signed[_SIGNED_HEADER.size:])

    def set(self, name: str, key, value) -> None:
        """ Write ``value`` for ``key`` in the cache ``name``; a value larger
        than a tenth of the ring is ignored. Raise ``TypeError`` if the key or
        the value can not be shared. """
        key_hash = self._hash(key)
        try:
            data = marshal.dumps(value)
        except ValueError as e:
            raise TypeError(f"shared memory: the value is not marshallable: {e}") from None
        mapping = self.mappings[name]

        entry_size = _HEADER_SIZE + len(data)
        if entry_size > mapping.max_entry_size:
            return

        offset = mapping.read_offset(_POSITION)
        if not mapping.start <= offset <= mapping.end - entry_size:
            offset = mapping.start  # no room left at the end: back to the start of the ring

        signed = _SIGNED_HEADER.pack(key_hash, len(data)) + data
        mapping.buf[offset:offset + entry_size] = self._mac(signed) + signed
        mapping.write_offset(_POSITION, offset + entry_size)
        mapping.write_offset(mapping.slot(key_hash), offset)  # last: the entry is complete

    def report(self) -> list[str]:
        return [
            f"{name}: ring at {mapping.read_offset(_POSITION) >> 20}/{mapping.end >> 20} MB"
            for name, mapping in self.mappings.items()
        ]


_shared: SharedMemory | None = None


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
        _shared = SharedMemory(sizes)
        _logger.info("shared memory: %s", config['shared_memory'])


def get_shared_memory() -> SharedMemory | None:
    return _shared


def shared_memory_size() -> int:
    """ The size of the mappings, mapped in every process: it counts in their
    virtual memory, but it is not their own. """
    return sum(_shared.sizes.values()) if _shared is not None else 0
