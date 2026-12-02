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
touches: tests/test_packing.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_packing.py` and `archive/test_packing_neg.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_packing.md` in the reports folder.

## Notes
- `TestPackingCommon` is imported by other addons (`stock_delivery`, ...): do not repoint them now (SKILL.md point 4, task `repoint-cross-addon-imports`).
- `result_package_id` only comes from `_check_entire_pack()` (history 30).
- The target file was renamed `test_packaging.py` -> `test_packing.py` (`TestPackaging` -> `TestPacking`), 2026-12-02, to avoid confusion with `product.packaging` (decision `rename-test-packaging-to-test-packing`, history 36). Its 3 tests are untouched by that rename.
- `stock.package` already grants full CRUD to `stock.group_stock_user`; don't default to `with_user(self.user_stock_manager)` for it (STATE.md gotchas, history 36).

## Where I stopped
(not started)
