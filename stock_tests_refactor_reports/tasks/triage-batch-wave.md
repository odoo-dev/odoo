---
id: triage-batch-wave
title: Triage archive/test_batch_picking.py + test_wave_picking.py + test_auto_waving.py
kind: triage
status: in-progress
owner: amahm
since: 2026-12-02
updated: 2026-12-03
bucket: 4 Batch & wave
size: 25 + 15 + 5 tests / 2396 lines
touches: tests/test_batch_wave.py, tests/common.py, tests/stock_tests.md, tests/archive/test_batch_picking.py, tests/archive/test_wave_picking.py, tests/archive/test_auto_waving.py, static/tests/tours/stock_picking_batch_tour.js
blocked-by:
when:
---
## Goal
Triage every test of the three batch/wave archived files: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_batch_wave.md` in the reports folder.

## Notes
Full detail: `test_batch_wave.md`.

**Flow not tested yet.**
With a maximum number of transfers or lines on the operation type, a ready transfer that would go over the limit
starts a new batch instead of joining the full one, and auto waves are cut at the same limits. A new batch ignores
the limits (bug 2 below).

**Bugs.**
Each reproduced.
1. **Validating a batch with nothing reserved does nothing.** The batch stays in progress with its transfers, but
   the chatter says they were removed from the batch. `stock_picking_batch.py:249`, `stock_picking.py:1231`.
2. **A new auto batch ignores the batch limits.** With a limit of 2 transfers (or 2 lines), 3 ready transfers for one
   contact and a 4th becoming ready make one batch of 4. Joining an existing batch respects the limits.
   `stock_picking.py:2094`, `:2104-2114`.
3. **Adding a line to a wave at quantity 0 crashes when its move has other lines.** `IndexError` at
   `stock_move_line.py:1452`.
4. **A transfer split into a wave doesn't get the wave's responsible.** A transfer added whole does. The split one
   keeps its original responsible (`assign_batch_user` runs on `write`, the split transfer is created).
5. **The batch's scheduled date doesn't reach its transfers.** Changing it on the batch form shows the new date on
   the transfers, but once saved they are back to their own dates. The transfer list shows the date read-only
   (`stock_picking_views.xml:82`), and the web client doesn't save read-only fields
   (`web/static/src/model/relational_model/record.js:878-884`).

## Where I stopped
Triage done: 45 archived tests → 30 tests in `test_batch_wave.py` (`TestBatchWave` 20, `TestBatchWaveAuto` 10),
all passing. The three archived files are deleted. Helpers `_add_pickings_to_batch`,
`_add_lines_to_wave`, `_enable_batch` in `common.py`.

Open: the flow and the 5 bugs above.
