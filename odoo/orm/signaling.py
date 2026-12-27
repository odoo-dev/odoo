# Part of Odoo. See LICENSE file for full copyright and licensing details.
""" Shared memory accelerator for the inter-process signaling.

The ``orm_signaling_*`` tables remain the source of truth for registry and
cache invalidations (see :meth:`Registry.get_sequences`). This module lets the
processes of a server skip querying them at the start of every transaction,
when a shared memory region proves that nothing changed.

The region holds one slot per database, identified by the database oid (see
:data:`SLOT_FIELDS`). A slot holds:

- ``seq_<name>``: the ``max(id)`` of every signaling table, as read in the
  database; they only grow;
- ``checked``: the sum of the sequences when they were last read; it only
  grows;
- ``announced``: raised before every COMMIT that signals changes, after the
  INSERT and while holding the table lock, to the sum of the *sequences* of
  the signaling tables (``last_value``, which is not transactional, so it
  includes the ids just inserted, and every id committed before);
- ``update_time``: when the sequences were last read in the database.

A new slot is not trusted before its sequences are read while holding the
table lock (``announced`` is set to ``UNKNOWN``): a writer may have
announced a commit in a previous slot of the database. When no slot is free,
the least recently updated one is taken.

The sequences can be trusted when ``checked >= announced``. Every commit
raised ``announced`` above the sum of the ``max(id)`` of any snapshot that
does not see it; so if ``checked >= announced``, the sequences were read in
a snapshot that sees all announced commits (each read updates all the
sequences and ``checked`` together, monotonically).

The sequences are updated by every process that reads them in the database:

- a reader whose check fails runs the SQL check, and updates the slot with
  the ``max(id)``, and their sum as ``checked``;
- after a COMMIT that signaled changes, the writer reads the sequences while
  holding the table lock (no transaction is then between its INSERT and its
  COMMIT, so ``checked`` is the sum of ``last_value``, which skips the gaps
  left by aborted transactions), updates its slot, and notifies the other
  servers on the system database (LISTEN/NOTIFY is per database) that the
  database changed (the payload is its oid);
- the listener (see :class:`Listener`), a thread per server (a worker
  process in the prefork server) with a single
  connection to the system database, expires the slot of the notified
  databases, so that the readers read their sequences again. It also reads
  the sequences of the new slots, and of the slots that stay with
  ``checked < announced`` (a writer that died before reading the
  sequences), while holding the table lock; it frees the slots of dropped
  databases, and updates a heartbeat in the region header.

A reader (see ``Transaction._check_signaling``) uses the slot if the listener
is alive, the slot was updated less than 2 seconds ago (this bounds the delay
to see the changes of another server whose notification was lost),
``checked >= announced``, and every sequence equals the corresponding label
of the process' registry and caches. It checks twice:

1. at transaction creation (no snapshot yet);
2. after the first statement that takes the snapshot: every commit of this
   server visible in the snapshot raised ``announced`` before committing.

On any doubt, the reader runs the SQL check in its snapshot.

Every server allocates its own region with its own listener thread: the
prefork master shares it with its workers; the threaded and gevent servers
allocate their own. Other processes (shell, scripts, tests) have no region and always
use the SQL check, but committing transactions always notify the listeners.

Concurrency notes:

- Writes are serialized by a thread lock plus ``fcntl.lockf`` (released by
  the kernel if a process dies), and wrapped in a per-slot seqlock. Readers
  take no lock and retry while a write is in progress.
- Python provides no memory barriers. The protocol relies on the hardware
  not reordering stores nor loads (x86-64). On weakly ordered CPUs (aarch64),
  a reader might observe the writes in another order.
"""
from __future__ import annotations

import contextlib
import logging
import mmap
import os
import select
import struct
import threading
import time
import typing
from collections import namedtuple

import psycopg2

from odoo.tools import SQL

from .registry import _CACHES_BY_KEY

if typing.TYPE_CHECKING:
    from collections.abc import Callable, Generator, Sequence

    from odoo.sql_db import Cursor


_logger = logging.getLogger('odoo.registry.signaling')

CHANNEL = 'orm_signaling'
SLOTS = int(os.getenv('ODOO_SIGNALING_SLOTS', '8096'))

FRESH = 2.0                         # slots updated before are not trusted (s)
PING = 0.5                          # listener ping interval (s)
HEARTBEAT = 3.0                     # listener considered dead after that (s)
REPAIR_DELAY = 5.0                  # checked < announced for that long (s)
MAINTENANCE = 1.0                   # listener maintenance interval (s)
UNKNOWN = 2 ** 62                   # 'announced' of a new slot, until a locked read
REQUEST_RETRY = 10.0                # registries without slot retry after that (s)


#
# Layout
#

# header: monotonic time (s) of the last listener ping
HEADER = struct.Struct('<d')
# first field of a slot
VERSION = struct.Struct('<q')

# fields of a slot, then 'seq_<name>' for every signaling name
SLOT_FIELDS = (
    'version',      # seqlock: odd while a write is in progress
    'oid',          # oid of the database, 0 when the slot is free
    'update_time',  # monotonic time (s) of the last read
    'announced',
    'checked',
)
# signaling names, in the order of the sequences in a slot
NAMES = ('registry', *_CACHES_BY_KEY)
SEQ_FIELDS = tuple(f'seq_{name}' for name in NAMES)
Slot = namedtuple('Slot', [*SLOT_FIELDS, *SEQ_FIELDS])  # noqa: PYI024
SLOT = struct.Struct('<qqdqq' + 'q' * len(NAMES))

# SQL expression of the sum of the sequences' last_value
LAST_VALUES = ' + '.join(f'(SELECT last_value FROM "orm_signaling_{name}_id_seq")' for name in NAMES)


class Region:
    """ Shared memory region of a server: a header and an array of slots. """

    def __init__(self, slots: int = SLOTS):
        self.size = slots
        self.fd = os.memfd_create('odoo-signaling', os.MFD_CLOEXEC)
        os.ftruncate(self.fd, HEADER.size + slots * SLOT.size)
        self.buffer = mmap.mmap(self.fd, HEADER.size + slots * SLOT.size, mmap.MAP_SHARED)
        # the oids and update times of all the slots, for fast lookups (all
        # fields are 8 bytes)
        step = SLOT.size // 8
        self._oids = memoryview(self.buffer)[HEADER.size:].cast('q')[SLOT_FIELDS.index('oid')::step]
        self._update_times = memoryview(self.buffer)[HEADER.size:].cast('d')[SLOT_FIELDS.index('update_time')::step]
        self._thread_lock = threading.Lock()
        os.register_at_fork(after_in_child=self._after_fork)

    def _after_fork(self) -> None:
        # the lock may have been held by another thread of the parent
        self._thread_lock = threading.Lock()

    # -- header

    def heartbeat(self) -> None:
        HEADER.pack_into(self.buffer, 0, time.monotonic())

    def listener_alive(self) -> bool:
        return time.monotonic() - HEADER.unpack_from(self.buffer, 0)[0] < HEARTBEAT

    # -- slots

    @contextlib.contextmanager
    def lock(self) -> Generator[None]:
        # Concurrency: fcntl locks belong to the process, hence the thread
        # lock. They are released when the process closes *any* fd on the
        # file, so the fd is never duplicated nor closed. With gevent,
        # lockf() blocks the whole process; critical sections are short.
        with self._thread_lock:
            import fcntl  # noqa: PLC0415
            fcntl.lockf(self.fd, fcntl.LOCK_EX, 1, 0, os.SEEK_SET)
            try:
                yield
            finally:
                fcntl.lockf(self.fd, fcntl.LOCK_UN, 1, 0, os.SEEK_SET)

    def _offset(self, index: int) -> int:
        return HEADER.size + index * SLOT.size

    def _load(self, index: int) -> tuple:
        """ Return the slot, without consistency guarantee. """
        return Slot._make(SLOT.unpack_from(self.buffer, self._offset(index)))

    def read(self, index: int) -> tuple | None:
        """ Return a consistent copy of the slot, or ``None``. """
        offset = self._offset(index)
        for _ in range(100):
            version, = VERSION.unpack_from(self.buffer, offset)
            if version & 1:
                continue
            data = self._load(index)
            if data.version == version and VERSION.unpack_from(self.buffer, offset)[0] == version:
                return data
        return None

    def update(self, index: int, **values) -> None:
        """ Update fields of the slot in a seqlock write section; the caller
        holds the lock. """
        offset = self._offset(index)
        version, = VERSION.unpack_from(self.buffer, offset)
        VERSION.pack_into(self.buffer, offset, version + 1)
        try:
            data = self._load(index)._replace(**values)
            SLOT.pack_into(self.buffer, offset, *data)
        finally:
            VERSION.pack_into(self.buffer, offset, version + 2)

    def oids(self) -> list[int]:
        return self._oids.tolist()

    def find(self, oid: int, hint: int = -1) -> int:
        """ Return the index of the slot of the given oid, or ``-1``. """
        if not oid:
            return -1
        if 0 <= hint < self.size and self._oids[hint] == oid:
            return hint
        try:
            return self.oids().index(oid)
        except ValueError:
            return -1

    def request(self, oid: int) -> int:
        """ Return the slot of the database, allocate it if necessary; when
        no slot is free, take the least recently updated one. """
        if not oid:
            return -1
        if (index := self.find(oid)) >= 0:
            return index
        with self.lock():
            if (index := self.find(oid)) >= 0:
                return index
            oids = self.oids()
            try:
                index = oids.index(0)
            except ValueError:
                update_times = self._update_times.tolist()
                index = update_times.index(min(update_times))
                _logger.info("Signaling: no free slot, evicting database %s", oids[index])
            # Concurrency: a writer may have announced a commit in the
            # evicted slot of the database; the slot is not trusted before
            # its sequences are read under the table lock (UNKNOWN). The oid
            # is set last: a reader may find the slot as soon as it is set.
            self.update(
                index, oid=0, update_time=time.monotonic(), announced=UNKNOWN, checked=0,
                **dict.fromkeys(SEQ_FIELDS, 0),
            )
            self.update(index, oid=oid)
            return index

    def update_if(self, index: int, oid: int, values: Callable[[tuple], dict]) -> None:
        """ Update the slot if it still belongs to the database ``oid``, with
        the fields returned by ``values(data)``, ``data`` being the slot. """
        with self.lock():
            data = self._load(index)
            if data.oid == oid:
                self.update(index, **values(data))

    def update_sequences(self, index: int, oid: int, sequences: Sequence[int | None], checked: int | None = None) -> None:
        """ Raise the sequences of the slot to the given ``max(id)``, read in
        one snapshot, and ``checked`` to their sum, or to the given value: the
        sum of the sequences' ``last_value``, read while holding the table
        lock, which must still be held. """
        sequences = [value or 0 for value in sequences]
        locked = checked is not None
        if not locked:
            checked = sum(sequences)

        def values(data):
            values = {
                field: value
                for field, value in zip(SEQ_FIELDS, sequences)
                if getattr(data, field) < value
            }
            values['update_time'] = time.monotonic()
            if data.checked < checked:
                values['checked'] = checked
            if locked and data.announced > checked:
                # Concurrency: no writer is between its INSERT and its
                # COMMIT, every announced commit is below the last values
                # (this lowers UNKNOWN)
                values['announced'] = checked
            return values

        self.update_if(index, oid, values)


_region: Region | None = None


def enabled() -> bool:
    """ Return whether the current server has a region. """
    return _region is not None


def init_region(*, listener_thread: bool = True) -> None:
    """ Create the region of the current server (once), and start its
    listener thread, unless the server runs the listener otherwise (in a
    worker process of the prefork server). """
    global _region  # noqa: PLW0603
    if _region is None and hasattr(os, 'memfd_create'):
        _region = Region()
        _logger.info("Signaling: created the shared memory region (%d slots)", _region.size)
        if listener_thread:
            # with gevent, the thread is a greenlet, and the listener's I/O
            # is cooperative (patched select, psycopg2 wait callback)
            thread = threading.Thread(target=Listener(_region).run, name='odoo.signaling', daemon=True)
            thread.start()


def read_locked(cr) -> tuple[list[int | None], int]:
    """ Read the sequences in the current transaction of the psycopg2 cursor
    ``cr``, and keep holding the table lock until its end. Return the
    ``max(id)`` of every table (in the order of :data:`NAMES`), and
    the sum of the ``last_value`` of their sequences. """
    tables = ', '.join(f'(SELECT max(id) FROM "orm_signaling_{name}")' for name in NAMES)
    cr.execute(
        "SET LOCAL lock_timeout = '1s'; "
        "LOCK TABLE orm_signaling_registry IN SHARE UPDATE EXCLUSIVE MODE; "
        f"SELECT {tables}, {LAST_VALUES}",
    )
    *sequences, checked = cr.fetchone()
    return sequences, checked


class RegistryHandle:
    """ The slot of a registry's database in the region of the server. """

    def __init__(self, oid: int = 0):
        self.oid = oid          # oid of the database, 0 when unknown
        self.index = -1         # last known index of the slot
        self.retry = 0.0        # when to request a slot again

    @property
    def region(self) -> Region | None:
        """ The region of the current server, if any. """
        return _region

    def slot(self) -> int:
        """ Return the index of the slot, request it if necessary; return
        ``-1`` when there is none. """
        region = self.region
        if region is None or not self.oid:
            return -1
        index = region.find(self.oid, self.index)
        if index < 0:
            if time.monotonic() < self.retry:
                return -1
            self.retry = time.monotonic() + REQUEST_RETRY
            index = region.request(self.oid)
        self.index = index
        return index

    def sequences(self) -> tuple[int, ...] | None:
        """ Return the sequences of the slot (in the order of
        :data:`NAMES`) if they can be trusted, otherwise ``None``: check in the
        database. """
        if (index := self.slot()) < 0 or not self.region.listener_alive():
            return None
        data = self.region.read(index)
        if (
            data is not None
            and data.oid == self.oid
            # not expired nor notified
            and time.monotonic() - data.update_time < FRESH
            # no change being committed, or committed and not read yet
            and data.checked >= data.announced
        ):
            return data[len(SLOT_FIELDS):]
        return None

    def update(self, sequences: Sequence[int | None]) -> None:
        """ Update the slot with the ``max(id)`` of the signaling tables (in
        the order of :data:`NAMES`), read in one snapshot. """
        if (index := self.slot()) >= 0:
            self.region.update_sequences(index, self.oid, sequences)

    def announce(self, cr: Cursor) -> None:
        """ Raise ``announced`` before the COMMIT of a transaction that
        signals changes, after its INSERT, while holding the table lock. """
        if (index := self.slot()) < 0:
            return
        # Concurrency: the sequences are not transactional, their last_value
        # includes the ids just inserted, and the ids of all the commits before
        cr.execute(SQL(f"SELECT {LAST_VALUES}"))  # noqa: S608
        announced = cr.fetchone()[0]
        self.region.update_if(index, self.oid, lambda data: {'announced': max(data.announced, announced)})

    def update_locked(self, cr: Cursor) -> None:
        """ After the COMMIT of a transaction that signaled changes: read the
        sequences while holding the table lock, and update the slot. """
        if (index := self.slot()) < 0:
            return
        cnx = cr._cnx
        try:
            with cnx.cursor() as pg_cr:
                sequences, checked = read_locked(pg_cr)
            # while holding the table lock
            self.region.update_sequences(index, self.oid, sequences, checked)
        except psycopg2.Error as e:
            # the listener repairs the slot later
            _logger.info("Signaling: cannot read the sequences after commit: %s", e)
        finally:
            with contextlib.suppress(psycopg2.Error):
                cnx.rollback()  # release the table lock

    def notify(self) -> None:
        """ Notify the listeners of all servers on the system database
        (LISTEN/NOTIFY is per database) that the database changed. """
        if not self.oid:
            return
        try:
            from odoo.sql_db import db_connect  # noqa: PLC0415
            from odoo.tools import config  # noqa: PLC0415
            with contextlib.closing(db_connect(config['db_system']).cursor()) as system_cr:
                system_cr.execute(SQL("SELECT pg_notify(%s, %s)", CHANNEL, str(self.oid)))
                system_cr.commit()
        except psycopg2.Error as e:
            _logger.warning("Signaling: cannot notify the other servers: %s", e)


class Listener:
    """ Listener of the server (a thread, or a worker of the prefork server),
    with a single connection to the system database:
    it applies the notifications of the writers, repairs and frees slots,
    and updates the heartbeat. """

    def __init__(self, region: Region | None = None):
        self.region = _region if region is None else region
        self.cnx = None
        self.next_connect = 0.0
        self.failures = 0
        self.last_ping = 0.0
        self.last_maintenance = 0.0
        self.stale_since: dict[int, float] = {}   # oid -> first time checked < announced

    def _connection_info(self, db_name: str) -> dict:
        from odoo import sql_db  # noqa: PLC0415
        _db, info = sql_db.connection_info_for(db_name)
        # detect silent network failures
        return dict(info, connect_timeout=5, keepalives=1, keepalives_idle=5, keepalives_interval=2, keepalives_count=2)

    def close(self) -> None:
        if self.cnx is not None:
            with contextlib.suppress(Exception):
                self.cnx.close()
            self.cnx = None

    def on_notify(self, payload: str) -> None:
        """ A database changed: expire its slot, so that readers read the
        sequences in the database again. """
        try:
            oid = int(payload)
        except ValueError:
            _logger.debug("Signaling: ignoring notification %r", payload)
            return
        if (index := self.region.find(oid)) >= 0:
            # recent enough to not be evicted first
            self.region.update_if(index, oid, lambda data: {'update_time': time.monotonic() - FRESH})

    def maintain(self) -> None:
        """ Read the sequences of the new slots, and of the slots that stay
        with ``checked < announced``. """
        region = self.region
        now = time.monotonic()
        stale = {}
        for index, oid in enumerate(region.oids()):
            if not oid or (data := region.read(index)) is None or data.oid != oid:
                continue
            if data.checked < data.announced:
                stale[oid] = self.stale_since.get(oid, now)
                # new slots are read right away
                if data.announced == UNKNOWN or now - stale[oid] > REPAIR_DELAY:
                    self.repair(index, oid)
                    stale.pop(oid)
        self.stale_since = stale

    def repair(self, index: int, oid: int) -> None:
        """ Read the sequences of the database of the slot (blocking). """
        with self.cnx.cursor() as cr:
            cr.execute("SELECT datname FROM pg_database WHERE oid = %s", [oid])
            row = cr.fetchone()
        if row is None:
            _logger.info("Signaling: freeing the slot of dropped database %s", oid)
            self.region.update_if(index, oid, lambda data: {'oid': 0})
            return
        try:
            with contextlib.closing(psycopg2.connect(**self._connection_info(row[0]))) as cnx, cnx.cursor() as cr:
                sequences, checked = read_locked(cr)
                # while holding the table lock
                self.region.update_sequences(index, oid, sequences, checked)
        except psycopg2.Error as e:
            _logger.info("Signaling: cannot repair the slot of %r: %s", row[0], e)
            return
        _logger.debug("Signaling: read the sequences of %r", row[0])

    def step(self) -> None:
        """ One iteration of the listener, which waits at most ``PING``:
        connect if necessary, apply the notifications, ping the connection,
        and maintain the slots. """
        from odoo.tools import config  # noqa: PLC0415
        try:
            if self.cnx is None:
                if time.monotonic() < self.next_connect:
                    time.sleep(PING)
                    return
                try:
                    cnx = psycopg2.connect(**self._connection_info(config['db_system']))
                    cnx.autocommit = True
                    with cnx.cursor() as cr:
                        cr.execute(f'LISTEN "{CHANNEL}"')
                except psycopg2.Error as e:
                    _logger.warning("Signaling: cannot connect to the system database: %s", e)
                    self.failures += 1
                    self.next_connect = time.monotonic() + min(30, 2 ** self.failures)
                    time.sleep(PING)
                    return
                self.cnx = cnx
                self.failures = 0
                _logger.info("Signaling: listening on the system database")

            cnx = self.cnx
            readable, _, _ = select.select([cnx], [], [], PING)
            if readable:
                cnx.poll()
            while cnx.notifies:
                notify = cnx.notifies.pop(0)
                if notify.channel == CHANNEL:
                    self.on_notify(notify.payload)

            now = time.monotonic()
            if now - self.last_ping >= PING:
                with cnx.cursor() as cr:
                    cr.execute("SELECT 1")
                self.last_ping = now
                # the listener is alive and connected
                self.region.heartbeat()

            if now - self.last_maintenance >= MAINTENANCE:
                self.last_maintenance = now
                self.maintain()
        except psycopg2.Error as e:
            _logger.warning("Signaling: lost connection to the system database: %s", e)
            self.close()
        except Exception:
            _logger.exception("Signaling: listener error")
            self.close()
            time.sleep(1)

    def run(self) -> None:
        """ Main loop of the listener thread, until the process ends. """
        _logger.info("Signaling: listener started")
        while True:
            self.step()
