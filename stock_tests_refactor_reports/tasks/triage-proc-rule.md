---
id: triage-proc-rule
title: Triage archive/test_proc_rule.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 7 Warehouse/routing
size: 24 tests / 1095 lines
touches: tests/test_warehouse_routing.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_proc_rule.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_proc_rule.md` in the reports folder.

## Notes
- `TestProcRuleLoad` is one test with an unconditional `skipTest`: dead weight.
- `TestProcRule` deliberately uses the *default* demo warehouse: confirm why before moving it onto `common.py` (00_MASTER_SUMMARY.md §4).
- `_create_procurement()` / `_sell()` already exist in `common.py` (history 27).

## Where I stopped
(not started)
