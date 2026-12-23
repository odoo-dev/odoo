# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""
Cache shared by all the processes of the server, stored in shared memory
(``/dev/shm``) with LMDB, in a single file for all the cached methods. Keys
and values are any :mod:`marshal`-able value; values are decoded directly
from the memory map (``buffers=True``).

There is no invalidation: keys must fully determine their value. A key is
``(scope, generation, *data)``: a new generation of a scope (e.g. a database,
after signaling) makes its older generations stale. LMDB keys are ordered:
the scope (a string without NUL), then the generation (big-endian 64-bit,
below 2**56: its first byte, 0, ends the scope), then ``repr(data)``; the end
of a key longer than LMDB supports is replaced by its hash.

The file takes memory up to its largest size, as it never shrinks: deleted
entries free pages that LMDB reuses for new entries. When the entries take
more than 80% of the map, the least recently used entries are evicted (see
below), the stale generations among them, as they are not read anymore.

The time of the LRU is ``clock_write``, the number of values stored, an
integer in the statistics. Each value starts with its clock, the time of its
last write or read (a 64-bit integer). A read only rewrites its value when its
clock is older than ``clock_write - REFRESH_RATIO * entries``: the recently
used entries are read without writing.

An eviction deletes the entries whose clock is older than ``last + (now -
last) * (1 - EVICT_TARGET)``, where ``now`` is ``clock_write`` and ``last`` is
``clock_evict``, the ``clock_write`` of the last eviction, in the statistics:
in a single pass on the entries, without sorting them. While the entries take
more than 60% of the map, it does more passes, with ``last`` the limit of the
previous pass.

An eviction runs after the write that needs it, in transactions of its own,
which delete at most ``EVICT_BATCH`` bytes each: the pages freed by a
transaction are only reusable once it is committed, and LMDB stores their
list in a record that needs free pages. A value larger than a page needs
contiguous pages: when the free pages are too fragmented for it, the write
fails (``MapFullError``) even if the entries take less than 80% of the map,
and it is retried once after an eviction.

The cache is only shared by the workers of a multi-process server (more than
one worker), with the library ``lmdb``, which creates it with
:func:`init_shared_cache`: otherwise, there is nothing to share, and
:class:`odoo.orm.cache.shmcache` falls back on ``ormcache``.

The cache is a file in a new directory in ``/dev/shm`` (tmpfs), or in
``ODOO_SHARED_CACHE_DIR``: each cache starts empty, and its directory is
removed when the process that created it exits.
"""
import atexit
import hashlib
import logging
import marshal
import os
import shutil
import struct
import time
import uuid

try:
    import lmdb
except ImportError:
    lmdb = None

_logger = logging.getLogger(__name__)

# evict when the entries take more than EVICT_START of the map, down to about
# EVICT_TARGET (see SharedCache._evict): LMDB needs free space, as its free
# pages get fragmented (a value needs contiguous pages), and a full map cannot
# even delete entries
EVICT_START = 0.80
EVICT_TARGET = 0.60

# the size of the entries deleted by a transaction of an eviction: LMDB stores
# the pages freed by a transaction in a single record of the freelist (8 bytes
# per page), which must fit in the free pages, possibly fragmented
EVICT_BATCH = 1 << 20

# an eviction by another process is ongoing if it started less than
# EVICT_TIMEOUT seconds ago
EVICT_TIMEOUT = 60

# a read rewrites its value with the current clock_write when its clock is
# older than clock_write - REFRESH_RATIO * entries
REFRESH_RATIO = EVICT_TARGET

CLOCK = struct.Struct('>Q')  # the clocks: 64-bit integers
CLOCK_KEYS = (b'clock_write', b'clock_evict')  # the clocks in the statistics

# the number of pages of the metadata in LMDB
META_PAGES = 2


class SharedCache:
    """ The cache: the entries are in the LMDB database ``data``, and the
    statistics, shared by all the processes, in the database ``stats`` (see
    :meth:`stats`). A value is its clock (see :data:`CLOCK`), then its
    marshaled data. """

    def __init__(self, map_size: int):
        # the processes cannot share an LMDB environment across fork(): the
        # workers need to open the files by name, so they stay in a directory,
        # new so that the database starts empty, and removed at exit
        # XXX what about other processes tampering with the file?
        self.map_size = map_size
        self._owner_pid = os.getpid()
        base = os.environ.get('ODOO_SHARED_CACHE_DIR') or '/dev/shm'
        os.makedirs(base, exist_ok=True)
        db_id = str(uuid.uuid4())
        self.path = os.path.join(base, f'odoo-server-cache-{db_id}')
        self._env = None
        self._main = self._data = self._stats = None
        atexit.register(self.remove)

    @property
    def env(self) -> 'lmdb.Environment':
        if self._env is None:
            env = lmdb.open(self.path, map_size=self.map_size, max_dbs=2, max_readers=1024, sync=False, metasync=False)
            env.reader_check()  # free the reader slots of dead processes, e.g. recycled workers
            self._main, self._data, self._stats = env.open_db(), env.open_db(b'data'), env.open_db(b'stats')
            self._env = env
        return self._env

    def close(self) -> None:
        if self._env is not None:
            self._env.close()
            self._env = None
            self._main = self._data = self._stats = None

    def remove(self) -> None:
        """ Close the cache, and remove its path if created by the
        current process (not by the processes it forked). """
        self.close()
        if os.getpid() == self._owner_pid:
            shutil.rmtree(self.path, ignore_errors=True)

    def make_key(self, key) -> bytes:
        """ The LMDB key of ``key``: its scope, its generation, then the
        ``repr`` of the rest of the key, whose end is replaced by its hash if
        too long for LMDB. """
        scope, generation, *data = key
        assert '\0' not in scope and 0 <= generation < 1 << 56, "invalid scope or generation"
        result = scope.encode() + struct.pack('>Q', generation) + repr(data).encode()
        if len(result) > (max_size := self.env.max_key_size()):
            digest = hashlib.blake2b(result, digest_size=32).digest()
            result = result[:max_size - len(digest)] + digest
        return result

    def get__(self, key, default=None):
        key = self.make_key(key)
        # read, then update the clock of the value in a write transaction if
        # it is too old (see REFRESH_RATIO)
        data = None
        with self.env.begin(buffers=True) as txn:
            value = txn.get(key, db=self._data)
            if value is None:
                return default
            result = marshal.loads(value[CLOCK.size:])
            clock_write = txn.get(b'clock_write', db=self._stats)
            if clock_write is not None:
                clock_write = CLOCK.unpack(clock_write)[0]
                clock = CLOCK.unpack(value[:CLOCK.size])[0]
                if clock < clock_write - txn.stat(self._data)['entries'] * REFRESH_RATIO:
                    # copy the buffer (only valid in the transaction), with the new clock
                    data = bytearray(value)
                    CLOCK.pack_into(data, 0, clock_write)
        if data is not None:
            try:
                with self.env.begin(write=True, buffers=True) as txn:
                    # unless evicted meanwhile
                    if txn.get(key, db=self._data) is not None:
                        txn.put(key, data, db=self._data)
            except lmdb.MapFullError:
                pass  # only the LRU is less accurate
        return result

    def set__(self, key, value) -> None:
        key = self.make_key(key)
        data = marshal.dumps(value)
        try:
            used = self._put(key, data)
        except lmdb.MapFullError:
            # no room for the pages of the value: the free pages are too
            # fragmented for its contiguous pages, evict and retry once
            self._evict(force=True)
            try:
                used = self._put(key, data)
            except lmdb.MapFullError:
                _logger.warning("Shared cache %s is full: a value of %d bytes is not stored", self.path, len(data))
                return
        if used > self.map_size * EVICT_START:
            self._evict()

    def _put(self, key: bytes, data: bytes) -> int:
        """ Store ``data`` at ``key``, and return the size in use (see
        :meth:`_used_size`). """
        with self.env.begin(write=True, buffers=True) as txn:
            clock = self._tick(txn)
            txn.put(key, clock + data, db=self._data)
            return self._used_size(txn)

    def clear(self) -> None:
        """ Delete all the entries (see :meth:`_delete_older`). """
        self._delete_older(None)

    def stats(self) -> dict:
        """ The size of the cache, and its evictions by all the processes:

        - ``map_size``, ``used``: the size of the map, and an estimation of
          its size in use (see :meth:`_used_size`), in bytes;
        - ``memory``: the memory taken by the file, in bytes;
        - ``entries``: the number of entries;
        - ``clock_write``: the time of the LRU, the number of values stored;
        - ``clock_evict``: the ``clock_write`` of the last eviction;
        - ``evictions``: the number of evictions;
        - ``first_eviction``, ``last_eviction``: the time of the first and of
          the last eviction (timestamps), or ``None``.
        """
        with self.env.begin() as txn:
            used = self._used_size(txn)
            entries = txn.stat(self._data)['entries']
            counters = {
                key.decode(): CLOCK.unpack(value)[0] if key in CLOCK_KEYS else marshal.loads(value)
                for key, value in txn.cursor(db=self._stats)
            }
        return {
            'map_size': self.map_size,
            'used': used,
            'memory': os.stat(os.path.join(self.path, 'data.mdb')).st_blocks * 512,
            'entries': entries,
            'clock_write': 0,
            'clock_evict': 0,
            'evictions': 0,
            'first_eviction': None,
            'last_eviction': None,
            **counters,
        }

    def format_stats(self) -> str:
        """ One line on :meth:`stats`, for the logs. """
        stats, mb = self.stats(), 1 << 20
        evictions = 'no evictions'
        if stats['evictions']:
            first, last = (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stats[name])) for name in ('first_eviction', 'last_eviction'))
            evictions = f"{stats['evictions']} evictions, first: {first}, last: {last}"
        return (
            f"Shared cache: {stats['used'] / mb:.1f}/{stats['map_size'] // mb} MB used ({stats['used'] * 100 / stats['map_size']:.1f}%), "
            f"{stats['memory'] / mb:.1f} MB of memory, {stats['entries']} entries; {evictions}"
        )

    def _tick(self, txn) -> bytes:
        """ Increment ``clock_write`` (the write count), and return it,
        packed. """
        clock = txn.get(b'clock_write', db=self._stats)
        clock = CLOCK.pack(CLOCK.unpack(clock)[0] + 1 if clock else 1)
        txn.put(b'clock_write', clock, db=self._stats)
        return clock

    def _used_size(self, txn) -> int:
        """ An estimation of the size of the map that new pages cannot use,
        in the transaction: the metadata, the pages of the databases (with
        the changes of the transaction, unlike ``env.stat()``), and the pages
        of the freelist itself, that stores a page number per free page.

        It does not count the free pages that LMDB cannot reuse yet: those
        still visible to the snapshot of a reader, and those freed by the
        current transaction, only reusable after its commit. Nor does it count the fragmentation of the
        free pages, as a value larger than a page needs contiguous pages:
        ``EVICT_START`` leaves room for them. """
        psize = txn.stat(self._data)['psize']
        pages = META_PAGES + sum(
            stat['branch_pages'] + stat['leaf_pages'] + stat['overflow_pages']
            for stat in map(txn.stat, (self._main, self._data, self._stats))
        )
        # the free pages, from the size of the file at the last commit
        free = max(self.env.info()['last_pgno'] + 1 - pages, 0)
        pages += -(-free * 8 // psize)
        return pages * psize

    def _evict(self, force: bool = False) -> None:
        """ Delete the least recently used entries, until the entries take at
        most ``EVICT_TARGET`` of the map, in passes on the entries, each in
        transactions of ``EVICT_BATCH`` bytes, so that the pages they free can
        be reused (see :meth:`_delete_older`). A pass deletes the entries whose
        clock is older than ``limit + (clock - limit) * (1 - EVICT_TARGET)``,
        where ``limit`` is the limit of the previous pass, initially the time
        of the last eviction (``clock_evict``), and ``clock`` is
        ``clock_write``. A single process evicts at once, unless ``force``,
        which does at least a pass, even if the entries take less than
        ``EVICT_START`` of the map. """
        self.env.reader_check()  # free the slots of dead readers, so that their pages can be reused
        start = time.time()
        try:
            with self.env.begin(write=True) as txn:
                used = self._used_size(txn)
                evicting = txn.get(b'evicting', db=self._stats)
                if not force and (
                    used <= self.map_size * EVICT_START  # evicted by another process meanwhile
                    or (evicting is not None and start - marshal.loads(evicting) < EVICT_TIMEOUT)
                ):
                    return
                clock = CLOCK.unpack(txn.get(b'clock_write', db=self._stats))[0]
                limit = txn.get(b'clock_evict', db=self._stats)
                limit = CLOCK.unpack(limit)[0] if limit is not None else 0
                now = marshal.dumps(start)
                count = txn.get(b'evictions', db=self._stats)
                txn.put(b'evictions', marshal.dumps(marshal.loads(count) + 1 if count else 1), db=self._stats)
                txn.put(b'first_eviction', now, db=self._stats, overwrite=False)
                txn.put(b'last_eviction', now, db=self._stats)
                txn.put(b'evicting', now, db=self._stats)

            while True:
                # at least 1, so that the passes end
                limit = min(limit + 1 + int((clock - limit) * (1 - EVICT_TARGET)), clock)
                t = time.monotonic()
                # all of them (as clear()) once limit reaches clock
                entries = self._delete_older(None if limit == clock else limit)
                with self.env.begin() as txn:
                    new_used = self._used_size(txn)
                _logger.info("Shared cache: eviction of %d entries older than %d (clock %d), from %.0f%% to %.0f%% of the map in %.0fms",
                             entries, limit, clock, used * 100 / self.map_size, new_used * 100 / self.map_size, (time.monotonic() - t) * 1000)
                if limit == clock or new_used <= self.map_size * EVICT_TARGET:
                    break
                used = new_used

            with self.env.begin(write=True) as txn:
                txn.put(b'clock_evict', CLOCK.pack(limit), db=self._stats)
                txn.delete(b'evicting', db=self._stats)
        except lmdb.MapFullError:
            _logger.warning("Shared cache %s is full: eviction stopped", self.path)

    def _delete_older(self, limit: int | None) -> int:
        """ Delete the entries whose clock is older than ``limit`` (all of them
        if ``None``), in a single pass on the entries, in transactions that
        delete at most ``EVICT_BATCH`` bytes: the pages freed by a transaction
        are only reusable after its commit, and their list (see
        ``EVICT_BATCH``) needs free pages. Return the number of entries
        deleted. """
        entries = 0
        start = b''  # the first key of the transaction
        while start is not None:
            size = 0
            with self.env.begin(write=True, buffers=True) as txn, txn.cursor(db=self._data) as cursor:
                # the key is empty after the last entry; the buffers are
                # invalidated by deletions, so read again after each one
                cursor.set_range(start)
                start = None
                while len(cursor.key()):
                    value = cursor.value()
                    if limit is None or CLOCK.unpack(value[:CLOCK.size])[0] < limit:
                        size += len(value)
                        cursor.delete()  # moves to the next entry
                        entries += 1
                        if size >= EVICT_BATCH and len(cursor.key()):
                            start = bytes(cursor.key())  # continue in a new transaction
                            break
                    elif not cursor.next():
                        break
        return entries


_shared_cache: SharedCache | None = None


def init_shared_cache(size: int) -> bool:
    """ Create the cache shared by the processes: called by a multi-process
    server, if ``lmdb`` is installed. """
    global _shared_cache  # noqa: PLW0603
    if lmdb is None:
        return False
    _shared_cache = SharedCache(size)
    # an LMDB environment must not be used across fork(), nor be closed in the
    # child process, as it would release the parent's reader slots: the parent
    # closes it, and the child does not inherit its map
    os.register_at_fork(before=_shared_cache.close)
    return True


def get_shared_cache() -> SharedCache | None:
    """ The cache shared by the processes, or ``None`` if not shared. """
    return _shared_cache


def shared_memory_size(*, reserve: bool = False) -> int:
    """ Return the virtual memory of the map of the shared cache in the current
    process, if opened, or with ``reserve``, if it may be opened later. A map
    takes its whole size of address space, but only its pages in use take
    memory, shared by all the processes: it is not the memory of the process. """
    if _shared_cache is not None and (reserve or _shared_cache._env is not None):
        return _shared_cache.map_size
    return 0
