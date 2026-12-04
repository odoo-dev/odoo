---
id: triage-immediate-and-picking-tours
title: Triage archive/test_immediate.py + test_picking_tours.py
kind: triage
status: in-progress
owner: arm
since: 2026-12-04
updated: 2026-12-04
bucket: 1 Transfer flow
size: 2 + 4 tests / 206 lines
touches: tests/test_transfer_flow.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_immediate.py` and `archive/test_picking_tours.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_immediate.md` in the reports folder.

## Notes
- `test_transfer_flow.py` already has an "Immediate validate" section (history 10, 29).
- Tours: check the JS side (`static/tests/tours/`) before dropping anything.

## Where I stopped
(not started)
