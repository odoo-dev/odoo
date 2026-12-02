---
id: triage-old-rules
title: Triage archive/test_old_rules.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 7 Warehouse/routing
size: 9 tests / 493 lines
touches: tests/test_warehouse_routing.py, tests/test_move.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_old_rules.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_old_rules.md` in the reports folder.

## Notes
- Not dead code: it guards the all-pull "rigid process" setup (00_MASTER_SUMMARY.md §4).
- `TestStockMoveMultiStepPull` (test_move.py) already rebuilds that setup in its `setUpClass` (history 27): reuse it rather than a second copy.

## Where I stopped
(not started)
