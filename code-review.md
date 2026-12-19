# Code review: master-signaling-shm-poc-krma

Review: `/code-review max`, run 2026-12-19 on commits 72408f7256c1 ("[IMP] orm: signaling in shared memory") and 7b29bab67772 ("[FIX] add concurrency issues").
All findings below were introduced by this branch.

## Data loss / broken behaviour

1. **odoo/sql_db.py:432 (important)**: Every commit, rollback or new Environment arms the signaling check. If anything is bumped in between, `Cursor.execute` raises ConcurrencyError on the next query, however long that takes. Only `serve_db` and `retrying()` handle it.
   - Scenario: fetchmail.py:289-312. The env creation arms the check, the IMAP/POP fetch runs, and the first query raises. The error is caught by `except Exception`, then `handled_message()` (DELE or \Seen) marks the email as handled, but it was never imported.
   - Also affected: mail.mail batches set to 'exception' (mail_mail.py:786), `_acquire_one_job` after `cron_cr.commit()`, autovacuum, postcommit hooks, and the shell's first command after idle.
   - Fix: run the check lazily before the transaction's first statement instead of raising after it, or handle the error in the cron, mail, autovacuum and bus callers.
2. **odoo/orm/signaling.py:129 (important)**: `registry_sequence` is now an instance-local counter seeded from `time.time_ns()`, but `registry_hash` (addons/web/models/ir_http.py:120,199) and api_doc (ETag, attachment name, `_gc_doc_index`) still treat it as database-wide.
   - Scenario: on restart, `IndexedDB._checkVersion` deletes the database before `_updateScheduledORMList`, so pending offline writes are lost. Every restart or load-balancer switch wipes the rpc, menu and localization caches. api_doc regenerates its index on each instance, and one instance's GC deletes the others' attachments.
   - Fix: give these consumers a version persisted in the database.
3. **odoo/sql_db.py:151 (important)**: `_FlushingSavepoint.__init__` calls `save_state()` before executing SAVEPOINT. If that SAVEPOINT raises ConcurrencyError, the TransactionState is never popped, and both `rollbacking()` and `committing()` fail with 'Pending savepoints not released'.
   - Scenario: l10n_id_pajakio efaktur_document.py:307-316, which commits and then opens a savepoint. Enterprise voip_porting_request.py:348, sale_tiktok and account_cleartax follow the same pattern. In retrying(), the handler's rollback raises AssertionError, giving a 500.
   - Fix: execute SAVEPOINT before `save_state()`, or pop the state when it raises.
4. **odoo/orm/signaling.py:31 (important)**: The unconditional `fcntl` import, `os.register_at_fork`, `mmap.MAP_SHARED` and unlinking a file that is still open mean Odoo no longer starts on Windows.
   - Fix: guard the POSIX-only parts and provide a fallback segment.
5. **odoo/http/router.py:414 (important, confirmed)**: The serve_db retry loop calls `_match_request` again on a request that the failed attempt already changed. http_routing's `_match` returns early when `is_frontend` is set, so `request.lang` is never set, and `_frontend_pre_dispatch` fails with AttributeError (HTTP 500).
   - Scenario: anonymous GET /shop while another worker bumps a cache.
   - Fix: reset `is_frontend`/`lang` before retrying, or retry the whole dispatch.

## Stale registry / caches

6. **odoo/orm/signaling.py:193 (important)**: Slots are keyed only by database name and survive DROP DATABASE. Drop, restore, rename and duplicate neither bump nor NOTIFY, so other workers and instances keep the old registry and caches, including `_compute_session_token`.
   - Fix: bump 'registry' on these operations, or tie the slot to an identifier specific to the database.
7. **odoo/orm/environments.py:766 (important)**: With a read replica, a lagging replica fills fresh caches with old data under the new sequence, and they get pushed to the registry. Revoked group or ACL access then stays in effect.
   - Fix: do not push cache layers from replica transactions, or tag them so they are revalidated.
8. **odoo/orm/environments.py:1045 (important)**: `committing()` tags the pushed cache layer with the freshly bumped sequence, even when another process invalidated the same cache after this transaction's snapshot. The old code used `seq + 1`.
   - Fix: have `bump()` return the previous value and retag only when it matches the sequence seen at check time.
9. **odoo/orm/environments.py:875 (important)**: On a savepoint rollback, `restore_state()` calls `_reset_registry_change()`, which takes the live segment sequence while the registry was set up from an older snapshot. The registry then never reloads.
   - Scenario: base_import dry run while another worker installs a module.
   - Fix: do not adopt a newer sequence when a snapshot already exists.
10. **odoo/orm/signaling.py:366 (important)**: The prefork master preloads the registries before WorkerSignaling starts listening, and the first `connect()` does not `bump_all`. NOTIFYs sent during that gap are lost, so workers can serve a stale registry after a restart or SIGHUP.
    - Fix: make LISTEN effective before preloading, or bump all slots on the first connection.
11. **odoo/orm/registry.py:1233 (important, rare)**: The `(-1, {})` "no slot" marker is stored as a real sequence by `setup_signaling` and `_reset_registry_change`. After that, the database ignores all invalidations.
    - Fix: never store -1, and treat -1 as 'reload'.
12. **odoo/orm/environments.py:1029 (important, not verified)**: If the connection drops before the client receives the COMMIT reply, the data may still be committed, yet both the local bump and the NOTIFY are skipped.
    - Fix: still bump and NOTIFY when the commit raises.

## Robustness / performance

13. **odoo/orm/signaling.py:440 (important)**: `Listener.process` validates only the JSON parsing and key access. A malformed payload, such as `{"db":1}`, raises AttributeError outside the try.
    - Effect: in threaded or gevent mode the listener thread dies for good. In prefork, WorkerSignaling is respawned and `bump_all('registry')` reloads every registry, which can be repeated at will.
    - Fix: validate the types inside the try and catch Exception for each notification.
14. **odoo/orm/registry.py:1286 (important)**: `_notify_changes` opens an unpooled db_system cursor before the main commit, while holding locks. If the system database is unreachable or out of connections, the business commit fails, including the first per-module commit of `-i/-u`.
    - Fix: send the NOTIFY after the commit (postcommit hook or a long-lived connection).
15. **odoo/http/retrying.py:67 (important)**: The rollback re-arms the check before the backoff sleep, so a bump during the sleep makes the retry raise ConcurrencyError again, adding up to about 30 s of latency.
    - Fix: roll back or re-check after the sleep.
16. **odoo/orm/signaling.py:451 (important)**: The listener never writes on its idle LISTEN connection.
    - Effect: `idle_session_timeout` or a proxy timeout causes a reconnect and a reload of all registries every few minutes. A dropped connection can go undetected for about 2 h.
    - Fix: run `SELECT 1` on each select timeout and/or set keepalives or tcp_user_timeout.
17. **addons/bus/session_helpers.py:34 (important)**: Checking a session needs a loaded registry again, which undoes 9bd3fe19be50. Registries thrash on multi-database gevent servers. A ConcurrencyError also escapes `_worker_loop`, which catches only `psycopg2.Error`.
    - Fix: validate against the signaling slot by database name.

## Minor

18. **odoo/addons/test_base/tests/test_orm/test_registry_signaling.py:259 (nit, not verified)**: The simulated commit sends real NOTIFYs and bumps the process-wide segment, but its cleanup restores the old caches. Later tests then see spurious "Invalidating caches after signaling" logs.
- Test patches are installed only on `cls.registry`.
- There is a dead `get_sequences(cr)` stand-in at odoo/tests/common.py:1160.
- In the serve_db retry loop, `cr.rollback()` can raise registry setup errors that are not wrapped in `RegistryError`.
- The `lockf` comment about the "current file offset" is wrong.
- Test segments leak their fd through `register_at_fork`.
