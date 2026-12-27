# Shared-memory signaling plan

Goal: make the shared memory an optional accelerator for the 20.0 signaling,
not a replacement. Workers skip the `orm_signaling_*` query at the start of a
transaction when the shared memory proves that nothing changed. The signaling
tables stay the source of truth, so workers fall back to them whenever the
shared memory is missing, stale or in doubt (for example, when the listener
dies).

## Configuration

- No option: the shared memory is always used when it exists, and the
  workers fall back on the signaling tables when it does not, or when the
  listener is unavailable.
- The listener updates a heartbeat in the region header after every
  successful ping of its connection (0.5 s). If it is older than 3 seconds,
  the listener is considered unavailable and the workers query the tables.
- Every server allocates a region, so that all of them use the same logic:
  the prefork master shares its region with its workers, and runs the
  listener in a worker process (`WorkerSignaling`); the threaded
  server and the gevent server (standalone or spawned by the prefork
  master) allocate their own, with their own listener thread. Shell,
  scripts, servers that stop after loading and test runs have no region and
  always query the tables. Committing transactions always notify.

## Shared memory region (`odoo/orm/signaling.py`)

- One region per server, created with `memfd_create` before forking. It is
  not kept across SIGHUP reloads: the listener worker stops with the other
  workers, and the new master creates a new region and listener.
- Header: the listener heartbeat only.
- One slot per database, allocated on demand by the workers (linear scan;
  `ODOO_SIGNALING_SLOTS`, default 8096); when no slot is free, the least
  recently updated one is taken. A new slot has `announced = UNKNOWN`, so
  it is not trusted before its sequences are read under the table lock (a
  writer may have announced a commit in an evicted slot of the database).
  Per slot:
  - `version`: seqlock counter, odd while a writer updates the slot;
  - `oid`: oid of the database, the key of the slot (0 = free);
  - `update_time`: when the sequences were last read in the database
    (`time.monotonic()`, float seconds);
  - `announced`: sum of the sequences (`last_value`) before the commits;
  - `checked`: sum of the sequences when they were last read;
  - `seq_registry`, `seq_<cache>`: `max(id)` of the `orm_signaling_*`
    tables.
- Layout: `struct` formats; a slot is unpacked directly into a namedtuple
  (`Region.Slot`); more per-registry data is added to `SLOT_FIELDS` and
  `SLOT_FORMAT`.
- Writes are guarded by a thread lock plus `fcntl.lockf`, and wrapped in the
  seqlock. Reads take no lock: a reader retries while the version is odd or
  changes. All values only grow.
- Every read of the sequences in one snapshot updates all the `seq_*`
  (`max`), `checked` (`max` with their sum) and `update_time` together.
- Soundness: a commit raised `announced` to the sum of the sequences'
  `last_value` after its INSERT, while holding the table lock. Any snapshot
  that does not see the commit has a sum of `max(id)` below that value (its
  table's `max(id)` is below the new id, and the other tables cannot have
  moved past their `last_value` without a later commit, which the snapshot
  would not see either). So `checked >= announced` proves that the
  sequences were read in a snapshot that sees all announced commits.
- Known limit: Python provides no memory barriers. The protocol is correct
  on x86-64 (TSO); on weakly ordered CPUs (aarch64) a reader might observe
  writes out of order.

## Writer, in `Transaction.committing()`

1. `LOCK TABLE orm_signaling_registry`, then `INSERT` for each name, as in
   20.0 (no `RETURNING id`).
2. Read the sum of the sequences' `last_value` (not transactional: it
   includes the ids just inserted, and every id committed before), and
   raise `announced` to it.
3. COMMIT.
4. After the commit, in a new transaction: take the table lock, read the
   `max(id)` and the sum of `last_value`, update the slot (`checked` = sum
   of `last_value`: no transaction is between its INSERT and its COMMIT, so
   the gaps of aborted transactions are skipped, and `announced` is lowered
   to it if above, e.g. `UNKNOWN`), release the lock. Then
   `pg_notify('orm_signaling', '<oid>')` on the system database
   (LISTEN/NOTIFY is per database): the database changed.
5. The caches published by the writer are labelled as in 20.0 (label + 1);
   a label matches `seq_*` only if no other change was signaled in between.
   Never move a shared label backwards: a push with a lower label than the
   registry's is dropped.

If the writer dies or fails between steps 2 and 4, `announced` stays above
`checked` until the listener repairs the slot (see below).

## Reader

1. At transaction creation, copy the caches and their labels. If the slot
   is usable (slot found for the registry's oid, listener alive,
   `update_time` less than 2 s ago), `checked >= announced`, and
   `seq_* == label` for the registry and every cache, defer the check to the
   first statement. Otherwise, run `get_sequences()` right away, which takes
   the snapshot exactly like 20.0, and update the slot with the sequences.
2. After the first statement that takes a snapshot, run the same check
   again. Any commit of this server visible in the snapshot raised
   `announced` before committing.
3. On any mismatch or doubt, run `get_sequences()` in the current snapshot,
   update the slot, and apply the 20.0 logic to the caches. If the registry
   changed, raise ConcurrencyError, because pending work would be lost.
4. Go straight to the SQL check:
   - for replica cursors (which also never publish caches nor update the
     slot);
   - for cursors that already ran a query (connection not idle);
   - before `copy_from`, `copy_to`, `copy_expert` and `callproc`;
   - before saving the state of a flushing savepoint.
5. Statements that do not take a snapshot (first keyword in the list of
   PostgreSQL's `PlannedStmtRequiresSnapshot()`: transaction control, LOCK,
   SET, RESET, SHOW, FETCH, MOVE, LISTEN, NOTIFY, UNLISTEN, CHECKPOINT;
   leading comments skipped) keep the check pending for the next statement.
   Deferring further is always safe; the only risk is a statement that
   takes no snapshot and is missing from the list.
6. Never move a shared label backwards. A transaction with an older snapshot
   uses private caches, and keeps a newer registry. A lower registry
   sequence seen at transaction creation on the primary means that the
   database was replaced, and reloads the registry.
7. `update_time` acts as a lease: an active database is read in SQL at most
   every 2 s per server, which bounds the delay to see the changes of
   another server whose notification was lost.

## Listener

- In the prefork server, a worker process (`WorkerSignaling`), spawned,
  watched (watchdog, memory limits, parent change) and respawned by the
  master like the other workers; `process_work()` runs one iteration of the
  listener (`Listener.step()`, at most 0.5 s of waiting).
- In the threaded and gevent servers (standalone or spawned by the prefork
  master), a daemon thread started with the region (`init_region()`); with
  gevent, the thread is a greenlet and its I/O cooperative (patched
  `select`, psycopg2 wait callback). It catches its errors and keeps
  running until the process ends.
- A single connection to the system database (`db_system`), in autocommit,
  with `LISTEN orm_signaling`, and TCP keepalives to detect silent network
  failures.
- On notification: expire the slot of the oid (`update_time` set 2 s in the
  past, so that it is not the first one evicted); readers then read the
  sequences in the database. The notifications of this server's writers
  also expire their slot: one more SQL check per change.
- Ping every 0.5 s; update the heartbeat after each successful ping.
- Every second, read the sequences of the new slots (`UNKNOWN`), and of the
  slots with `checked < announced` for 5 s: find the database name by oid
  (free the slot if the database was dropped), connect, read the sequences
  under the table lock, and update the slot while holding it.

## Implementation

- `odoo/orm/signaling.py`: region and slot (struct + namedtuple)
  operations, `check()`, `update_sequences()`, `announce()` (before the
  commit), `committed()` (after the commit: read under lock, NOTIFY on the
  system database), listener (`Listener.step()`, `run()` for the thread).
- `odoo/orm/registry.py`: `setup_signaling()` reads the oid and requests the
  slot; `_signal_changes()` inserts as in 20.0 and announces.
- `odoo/orm/environments.py`: `_check_signaling()` (creation),
  `_check_signaling_snapshot()` (after the first statement),
  `_check_signaling_sql()` (forced SQL check), `_get_sequences()` (SQL
  check, updates the slot), `_apply_sequences()` (the 20.0 logic, plus the
  monotonic labels); `committing()` calls `signaling.committed()` after the
  commit, and publishes the caches as in 20.0, never moving a shared label
  backwards.
- `odoo/sql_db.py`: deferred check in `Cursor.execute()`, run on a separate
  psycopg2 cursor so that the results of the first statement are kept;
  `_FlushingSavepoint` and the raw psycopg2 methods resolve it first;
  `Cursor._replica`. `TestCursor` never uses the shared memory.
- `odoo/service/server.py`: `init_region()` in the prefork master before
  preloading and forking, with the listener in `WorkerSignaling`; in the
  threaded and gevent servers, `init_region()` also starts the listener
  thread.
- Unit tests of the region and listener callbacks:
  `odoo/addons/test_base/tests/test_orm/test_signaling_shm.py` (not run).

## Tests (multi-process tests still to write; nothing run yet)

Using separate processes:

- Invalidate in one worker and read in another right after the commit
  returns: never stale.
- Commit between the creation check and the first query, for a cache and
  for the registry.
- SIGKILL a writer before and after its commit, and while it holds the lock.
- Terminate the listener's backend (`pg_terminate_backend`), and drop its
  packets without a TCP reset.
- Reload with SIGHUP under load. Drop, duplicate and restore a database
  under load.

## Known limits

- Changes made by another server are seen once its NOTIFY (sent after its
  commit, on the system database) reaches this server's listener, or at the
  latest 2 s later (`update_time`). Within one server, a change is never
  missed.
- A writer that dies between its COMMIT and its read of the sequences
  leaves `checked < announced`: the workers of this server query the tables
  until the listener repairs the slot (5 s).
- A ConcurrencyError raised at the first statement (registry changed
  between the transaction creation and its first query) is retried only by
  callers that handle it (`retrying()`, cron). Long gaps between the
  creation and the first query (for example, fetching mail before the first
  query) make this more likely.
- After a commit that signaled, the writer takes the table lock once more,
  and uses a connection to the system database (pooled) for the NOTIFY.
- Windows: no region (memfd/fcntl unavailable), the tables are queried.
- Servers running an older version do not send the NOTIFY; their changes
  are seen at the latest 2 s later.
