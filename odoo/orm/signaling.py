# Part of Odoo. See LICENSE file for full copyright and licensing details.
""" Inter-process signaling of registry and ormcache invalidations.

The sequences of every database live in a shared memory segment, which is
allocated by the main process and inherited by forked processes (workers).
Reading a sequence is lock-free and does not query the database.

The processes sharing a segment form an *instance* (one ``odoo-bin``). When a
transaction invalidates the registry or some caches, the committing process
bumps the sequences in the segment, then notifies the other instances with
``NOTIFY orm_signaling`` on the system database. Each instance runs a
:class:`Listener` that bumps the sequences in its segment upon notification.

Sequence values are local to an instance; they are only meaningful for
detecting changes inside that instance.

Concurrency overview (details in comments marked "Concurrency"):

- Within an instance, a change is visible to other processes only once the
  committing process bumps the segment, *after* the database commit. Other
  instances see it even later, when their listener processes the NOTIFY.
  Meanwhile, transactions may use stale caches or a stale registry.
- Reading the segment is not tied to the database snapshot of the
  transaction (unlike the former SQL query, which took the snapshot).
- Notifications are not durable: they are lost if the committing process
  dies between the database commit and the commit of the NOTIFY, if
  committing the NOTIFY fails, or while no listener is connected.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import mmap
import os
import select
import tempfile
import threading
import time
import typing
import uuid

import psycopg2

from odoo import sql_db
from odoo.tools import SQL, config

if typing.TYPE_CHECKING:
    from collections.abc import Collection, Iterable

    from odoo.sql_db import Cursor

_logger = logging.getLogger('odoo.registry')

CHANNEL = 'orm_signaling'
# custom function to call instead of default PostgreSQL's `pg_notify`
ODOO_NOTIFY_FUNCTION = os.getenv('ODOO_NOTIFY_FUNCTION', 'pg_notify')
# number of database slots in the segment
SLOTS = int(os.getenv('ODOO_SIGNALING_SLOTS', '1024'))
# number of consecutive slots where a database may be stored
WINDOW = 16

# header words
_H_GENERATION = 0   # last generated sequence value
_H_CONNECTIONS = 1  # number of listener connection attempts
_HEADER_SIZE = 8
# slot words: key, used, then one sequence per signal name
_S_KEY = 0
_S_USED = 1
_S_VALUES = 2


def _key(db_name: str) -> int:
    """ Return the non-zero 64-bit key of a database in the segment. """
    key = int.from_bytes(hashlib.blake2b(db_name.encode(), digest_size=8).digest())
    return key or 1


class Segment:
    """ Shared memory segment holding the signaling sequences.

    The segment is an array of unsigned 64-bit words: a header followed by
    ``slots`` slots. A database is stored in the first matching or free slot
    among ``WINDOW`` consecutive slots starting at its hash; when all of them
    are taken, the least recently used one is reassigned.

    Every sequence is assigned from a global generation counter, so values are
    never reused, not even by a reassigned slot. Readers compare sequences for
    equality, which makes lock-free reads safe: a torn read can only produce
    a spurious invalidation.

    Writes are serialized between processes with a lock on the backing file
    (released by the kernel if the process dies), and between threads with a
    regular lock.

    Concurrency: Python gives no atomicity nor ordering guarantee on shared
    memory accesses. In practice, an aligned 8-byte item of a memoryview is
    read and written with a single load/store on x86-64 and aarch64, but it
    relies on how the C compiler implements ``memcpy`` in CPython. There is no
    memory barrier for readers: on weakly ordered CPUs (aarch64), a reader may
    observe the writes of :meth:`allocate` or :meth:`bump` out of order, e.g.
    the new key of a slot with the values of its previous database. Since
    values are unique, this results in a spurious invalidation (or registry
    reload), never in a missed one. Writers are ordered by the lock syscalls.

    Concurrency: a torn read mixing the halves of two values could, in
    theory, equal an older value of the same counter only if the low 32 bits
    wrapped around between them, i.e. after 2**32 bumps.
    """

    def __init__(self, names: Iterable[str], slots: int = SLOTS):
        self.names = tuple(names)
        self.index = {name: _S_VALUES + i for i, name in enumerate(self.names)}
        self.slots = slots
        self.slot_size = _S_VALUES + len(self.names)
        self.instance = uuid.uuid4().hex
        size = (_HEADER_SIZE + slots * self.slot_size) * 8
        if hasattr(os, 'memfd_create'):
            self._fd = os.memfd_create('odoo-signaling')
        else:
            fd, path = tempfile.mkstemp(prefix='odoo-signaling-')
            os.unlink(path)
            self._fd = fd
        os.ftruncate(self._fd, size)
        self._mmap = mmap.mmap(self._fd, size, mmap.MAP_SHARED)
        self.words = memoryview(self._mmap).cast('Q')
        # start from the current time to avoid reusing values across restarts
        self.words[_H_GENERATION] = time.time_ns() // 1000
        self._thread_lock = threading.Lock()
        # Concurrency: if another thread holds the thread lock when forking,
        # the child would deadlock on it; the fcntl lock is not inherited by
        # the child, but the parent's thread completes its writes in the
        # shared memory anyway.
        os.register_at_fork(after_in_child=self._after_fork)

    def _after_fork(self) -> None:
        # the lock may have been held by another thread of the parent
        self._thread_lock = threading.Lock()

    def lock(self) -> _SegmentLock:
        return _SegmentLock(self)

    def _offset(self, slot: int) -> int:
        return _HEADER_SIZE + slot * self.slot_size

    def _next(self) -> int:
        """ Return a new sequence value (must hold the lock). """
        words = self.words
        value = words[_H_GENERATION] + 1
        words[_H_GENERATION] = value
        return value

    def find(self, db_name: str, hint: int = -1) -> int:
        """ Return the slot of the database, or ``-1``. """
        key = _key(db_name)
        words = self.words
        if hint >= 0 and words[self._offset(hint) + _S_KEY] == key:
            return hint
        start = key % self.slots
        for i in range(WINDOW):
            slot = (start + i) % self.slots
            if words[self._offset(slot) + _S_KEY] == key:
                return slot
        return -1

    def read(self, db_name: str, slot: int) -> tuple[int, ...] | None:
        """ Return the sequences stored in the given slot of the database,
        or ``None`` if the slot does not belong to the database anymore. """
        words = self.words
        offset = self._offset(slot)
        key = _key(db_name)
        if words[offset + _S_KEY] != key:
            return None
        # Concurrency: the values are read without lock, one word at a time;
        # they may mix values from before and after a concurrent bump(), which
        # is fine as long as each counter is compared separately.
        values = tuple(words[offset + _S_VALUES:offset + self.slot_size])
        if words[offset + _S_KEY] != key:
            # the slot was reassigned while reading
            return None
        # mark as used, avoid writing the shared memory on every read
        # Concurrency: written without lock, it may be written after the slot
        # was reassigned to another database, or overwrite a concurrent update;
        # this only affects the choice of the slot to reassign.
        now = int(time.monotonic())
        if words[offset + _S_USED] != now:
            words[offset + _S_USED] = now
        return values

    def allocate(self, db_name: str) -> int:
        """ Return the slot of the database, assign one if necessary. """
        if (slot := self.find(db_name)) >= 0:
            return slot
        key = _key(db_name)
        with self.lock():
            # look again while holding the lock
            if (slot := self.find(db_name)) >= 0:
                return slot
            words = self.words
            start = key % self.slots
            candidates = [(start + i) % self.slots for i in range(WINDOW)]
            slot = next(
                (s for s in candidates if words[self._offset(s) + _S_KEY] == 0),
                None,
            )
            if slot is None:
                # Concurrency: the database of the reassigned slot may be in
                # use; all its registries in the instance are reloaded, and
                # reloading allocates a slot again, which may reassign another
                # one. With more active databases than slots in a window, the
                # instance may keep reloading registries.
                slot = min(candidates, key=lambda s: words[self._offset(s) + _S_USED])
                _logger.info("Signaling: no free slot for database %r, reassigning slot %d", db_name, slot)
            offset = self._offset(slot)
            # invalidate the slot before changing its content
            words[offset + _S_KEY] = 0
            for i in range(_S_VALUES, self.slot_size):
                words[offset + i] = self._next()
            words[offset + _S_USED] = int(time.monotonic())
            words[offset + _S_KEY] = key
            return slot

    def bump(self, db_name: str, names: Collection[str]) -> dict[str, int]:
        """ Assign new sequences for the given names of the database, and
        return them. Nothing is done if the database has no slot. """
        # Concurrency: ignoring a database without slot is correct because a
        # registry allocates its slot before reading the database (see
        # Registry.setup_signaling): a change committed before the allocation
        # is visible to the registry; a change committed after is signaled
        # in the slot.
        result = {}
        with self.lock():
            slot = self.find(db_name)
            if slot < 0:
                return result
            offset = self._offset(slot)
            for name in names:
                if (index := self.index.get(name)) is not None:
                    self.words[offset + index] = result[name] = self._next()
        return result

    def bump_all(self, name: str) -> None:
        """ Assign a new sequence for the given name in all databases. """
        index = self.index[name]
        with self.lock():
            words = self.words
            for slot in range(self.slots):
                offset = self._offset(slot)
                if words[offset + _S_KEY]:
                    words[offset + index] = self._next()

    def register_connection(self) -> int:
        """ Increment and return the number of listener connection attempts. """
        with self.lock():
            self.words[_H_CONNECTIONS] += 1
            return self.words[_H_CONNECTIONS]


class _SegmentLock:
    __slots__ = ('segment',)

    def __init__(self, segment: Segment):
        self.segment = segment

    # Concurrency:
    # - fcntl locks are per process, hence the additional thread lock.
    # - lockf() locks from the current file offset to the end of file; the
    #   offset of the fd must never change (it is shared with forked processes),
    #   or processes would lock different ranges.
    # - The process loses its fcntl locks when it closes *any* fd on the file;
    #   the fd must not be closed nor duplicated and closed.
    # - With gevent, lockf() blocks the whole process (not only the greenlet)
    #   while another process holds the lock; critical sections are short.
    # - The lock is released if the process dies; a process killed in the
    #   middle of allocate() leaves a free slot (key 0), in the middle of
    #   bump() only some of the names are bumped, and the other instances are
    #   not notified either.

    def __enter__(self):
        self.segment._thread_lock.acquire()
        try:
            fcntl.lockf(self.segment._fd, fcntl.LOCK_EX)
        except BaseException:
            self.segment._thread_lock.release()
            raise

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            fcntl.lockf(self.segment._fd, fcntl.LOCK_UN)
        finally:
            self.segment._thread_lock.release()


_segment: Segment | None = None
_segment_lock = threading.Lock()


def get_segment(*, listen: bool = True) -> Segment:
    """ Return the segment of the current instance, create it if necessary.

    When creating the segment, a listener thread is started for the instance
    (any process using a registry: server, shell, scripts...), unless
    ``listen`` is false; the caller must then run a :class:`Listener` itself
    (e.g. the prefork server, which cannot fork with a listening thread).

    The segment must be created before forking processes that should share it.
    """
    # Concurrency: a process forked before the segment is created (or exec'd,
    # like the gevent server) creates its own segment, i.e. it is a separate
    # instance with its own listener; it sees the changes of the other
    # processes through NOTIFY only, hence with a delay. Forked processes do
    # not inherit the listener thread, but share the segment it updates.
    global _segment  # noqa: PLW0603
    if _segment is None:
        with _segment_lock:
            if _segment is None:
                from .registry import _CACHES_BY_KEY  # noqa: PLC0415
                segment = Segment(['registry', *_CACHES_BY_KEY])
                if listen:
                    # Concurrency: start listening before any registry
                    # allocates a slot, i.e. before reading the database, so
                    # that no change is missed. Other threads wait for the
                    # segment, hence for LISTEN to be effective.
                    start_listener_thread(segment)
                _segment = segment
    return _segment


def notify(cr: Cursor, db_name: str, names: Collection[str]) -> None:
    """ Notify the other instances that the given names of the database have
    been invalidated. The notification is sent when ``cr`` (a cursor on the
    system database) commits. """
    payload = json.dumps({
        'db': db_name,
        'names': sorted(names),
        'instance': get_segment().instance,
    })
    cr.execute(SQL("SELECT %s(%s, %s)", SQL.identifier(ODOO_NOTIFY_FUNCTION), CHANNEL, payload))


class Listener:
    """ Listen to the notifications of other instances and update the segment.

    The listener holds a cursor on the system database.
    Use :meth:`run` in a thread, or :meth:`connect`, :meth:`fileno` and
    :meth:`process` in an event loop.
    """

    def __init__(self, segment: Segment | None = None):
        self.segment = segment or get_segment()
        self.cr: Cursor | None = None

    @property
    def connected(self) -> bool:
        return self.cr is not None

    def connect(self) -> bool:
        """ Connect and listen to notifications; return whether successful. """
        self.close()
        # any previous attempt may have missed notifications
        # Concurrency: the first connection does not bump anything, so changes
        # made before LISTEN is effective are missed by registries loaded
        # earlier in the instance (e.g. preloaded by the prefork server before
        # spawning the listener worker).
        reconnecting = self.segment.register_connection() > 1
        cr = None
        try:
            cr = sql_db.db_connect(config['db_system']).cursor()
            # LISTEN / NOTIFY doesn't work in recovery mode
            cr.execute("SELECT pg_is_in_recovery()")
            if cr.fetchone()[0]:
                _logger.warning("Signaling: PG cluster in recovery mode, cannot listen to other instances")
                cr.close()
                return False
            cr.execute(SQL("LISTEN %s", SQL.identifier(CHANNEL)))
            cr.commit()
        except psycopg2.Error as e:
            _logger.warning("Signaling: cannot listen to other instances: %s", e)
            if cr is not None:
                self._close_cursor(cr)
            return False
        self.cr = cr
        # Concurrency: bump after LISTEN is committed, so that every change is
        # either notified or covered by the bump. This reloads every registry
        # of the instance at once (thundering herd on the database).
        if reconnecting:
            _logger.info("Signaling: listener reconnected, reloading all registries")
            self.segment.bump_all('registry')
        _logger.debug("Signaling: listening to other instances")
        return True

    @staticmethod
    def _close_cursor(cr: Cursor) -> None:
        # close the connection, so that it does not go back to the pool
        # while listening
        try:
            cr._cnx.close()
        except psycopg2.Error:
            pass
        try:
            cr.close()
        except psycopg2.Error:
            pass

    def close(self) -> None:
        if self.cr is not None:
            self._close_cursor(self.cr)
            self.cr = None

    def fileno(self) -> int:
        assert self.cr is not None
        return self.cr._cnx.fileno()

    def process(self) -> None:
        """ Process pending notifications; raise if the connection is lost. """
        assert self.cr is not None
        conn = self.cr._cnx
        # Concurrency: notifications are delivered only between transactions;
        # never leave a transaction open on this cursor, or notifications are
        # delayed until it ends.
        conn.poll()
        segment = self.segment
        while conn.notifies:
            notify = conn.notifies.pop(0)
            try:
                payload = json.loads(notify.payload)
                if payload['instance'] == segment.instance:
                    continue
                db_name = payload['db']
                names = payload['names']
            except (ValueError, KeyError, TypeError):
                _logger.warning("Signaling: invalid notification %r", notify.payload)
                continue
            if 'registry' in names:
                names = ['registry']
            # Concurrency: there is a delay between the commit in the other
            # instance and this bump; during that time, transactions of this
            # instance use stale caches or a stale registry.
            if segment.bump(db_name, names):
                _logger.info("Signaling: %r invalidated by another instance: %s", db_name, names)

    def run(self, stop_event: threading.Event | None = None, timeout: float = 60) -> None:
        """ Listen until ``stop_event`` is set, reconnect on errors. """
        stop_event = stop_event or threading.Event()
        while not stop_event.is_set():
            if not self.connected and not self.connect():
                stop_event.wait(timeout)
                continue
            try:
                select.select([self], [], [], timeout)
                self.process()
            except (OSError, psycopg2.Error) as e:
                _logger.warning("Signaling: lost connection: %s", e)
                self.close()
        self.close()


def start_listener_thread(
    segment: Segment | None = None,
    stop_event: threading.Event | None = None,
) -> threading.Event:
    """ Run a :class:`Listener` in a daemon thread until ``stop_event`` is set;
    return the stop event. The listener connects synchronously, so that
    LISTEN is effective when returning (unless the connection fails). """
    stop_event = stop_event or threading.Event()
    listener = Listener(segment)
    listener.connect()
    threading.Thread(
        target=listener.run,
        args=(stop_event,),
        name="odoo.service.signaling",
        daemon=True,
    ).start()
    return stop_event
