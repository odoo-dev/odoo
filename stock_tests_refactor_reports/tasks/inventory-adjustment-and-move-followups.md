---
id: inventory-adjustment-and-move-followups
title: Follow-ups on test_inventory_adjustment.py / test_move.py (already-triaged files)
kind: cleanup
status: done
owner: arm
since: 2026-12-01
updated: 2026-12-02
bucket: 2 + 5
size: done — see history 36
touches: tests/common.py, tests/test_inventory_adjustment.py, tests/test_move.py, tests/test_lot_serial.py, tests/test_scrap.py, tests/test_warehouse_routing.py, tests/test_packaging.py (-> test_packing.py), tests/stock_tests.md
blocked-by:
when:
---
## Goal
A batch of corrections/additions on `test_inventory_adjustment.py` and
`test_move.py` (both already fully triaged — see STATE.md), done in the
session right before the skill split (history 33) as a `git stash`, then
reconciled onto this layout afterward. Opened retroactively so the board has
a record of it; it was finished before `status`/`owner` existed to track it
live.

## Notes
Full detail: `history/2026-12-02_arm_36_reconcile-stashed-batch-onto-skill-split.md`,
decisions `serial-not-lot-variable-naming` and
`rename-test-packaging-to-test-packing`. Short version: strengthened the
basic apply-inventory test, restored `_gather`/`_get_available_quantity`
coverage, moved a chained-moves-reservation test into
`TestStockMoveMultiStepPull` (rewritten onto its real pull chain), added a
`keep_difference` sibling test and a zero-quantity-move test, merged
`_create_scrap`/`_scrap`, renamed `test_packaging.py` -> `test_packing.py`,
de-elevated `with_user(self.user_stock_manager)` on `stock.package`/
`stock.quant` creation, renamed `lot` -> `serial` variables for
`product_serial` records. Verified: full `/stock` tag 198/198, 0 errors.

## Where I stopped
Done — nothing left open from this batch. The commit is
`75402fc1e359` "[IMP] stock: inventory tests".
