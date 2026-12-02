---
id: triage-batch-wave
title: Triage archive/test_batch_picking.py + test_wave_picking.py + test_auto_waving.py
kind: triage
status: in-progress
owner: amahm
since: 2026-12-02
updated: 2026-12-02
bucket: 4 Batch & wave
size: 25 + 15 + 5 tests / 2396 lines
touches: tests/test_batch_wave.py, tests/common.py
blocked-by:
when:
---
## Goal
Triage every test of the three batch/wave archived files: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_batch_wave.md` in the reports folder.

## Notes
- `test_batch_wave.py` is still an empty scaffold.
- `TestStockBatchCommon` was dropped from `common.py`: re-add only if the ported tests need it.
- Class name collision: `TestBatchPicking` is defined in both `test_batch_picking.py` and `test_wave_picking.py` (00_MASTER_SUMMARY.md §4).
- Big enough to split into two tasks if two people want it.

## Where I stopped
(not started)
