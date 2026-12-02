---
id: triage-quant
title: Triage archive/test_quant.py
kind: triage
status: in-progress
owner: arm
since: 2026-12-02
updated: 2026-12-02
bucket: 2 + 5
size: 68 tests / 1921 lines
touches: tests/test_move.py, tests/test_inventory_adjustment.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_quant.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_quant.md` in the reports folder.

## Notes
- Split by topic: removal-strategy tests -> `test_move.py` (bucket 2), quant CRUD / relocate -> `test_inventory_adjustment.py` (bucket 5).
- `stock.quant._update_available_quantity()` returns `(qty, in_date)`, not a quant (STATE.md gotchas).
- `stock.quant` already grants full CRUD to `stock.group_stock_user`; don't default to `with_user(self.user_stock_manager)` to create one (STATE.md gotchas, history 36).

## Where I stopped
(not started)
