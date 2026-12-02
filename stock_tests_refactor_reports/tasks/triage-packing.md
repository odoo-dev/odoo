---
id: triage-packing
title: Triage archive/test_packing.py + test_packing_neg.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 3 Packaging
size: 41 + 1 tests / 2457 lines
touches: tests/test_packaging.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_packing.py` and `archive/test_packing_neg.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_packing.md` in the reports folder.

## Notes
- `TestPackingCommon` is imported by other addons (`stock_delivery`, ...): do not repoint them now (SKILL.md point 4, task `repoint-cross-addon-imports`).
- `result_package_id` only comes from `_check_entire_pack()` (history 30).

## Where I stopped
(not started)
