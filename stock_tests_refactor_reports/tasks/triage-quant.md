---
id: triage-quant
title: Triage archive/test_quant.py
kind: triage
status: done
owner: arm
since: 2026-12-02
updated: 2026-12-04
bucket: 2 + 5
size: 68 tests / 1921 lines
touches: tests/test_move.py, tests/test_inventory_adjustment.py, tests/test_packing.py, tests/test_lot_serial.py, tests/common.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_quant.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_quant.md` in the reports folder.

## Notes
- Split by topic: removal-strategy tests -> `test_move.py` (bucket 2), everything else `stock.quant`-related (incl. core available-quantity mechanics) -> `test_inventory_adjustment.py` (bucket 5) - `stock.quant` in general maps to the inventory bucket now, not by which feature happens to exercise it most (SKILL.md point 23).
- `stock.quant._update_available_quantity()` returns `(qty, in_date)`, not a quant (STATE.md gotchas).
- `stock.quant`/`stock.package` already grant `cru` (no `unlink`) to `stock.group_stock_user`; don't default to `with_user(self.user_stock_manager)` to create one (STATE.md gotchas, history 36, 37).
- `_get_available_quantity`/`_update_available_quantity` both `sudo()` internally - no access boundary to test via a restricted user (STATE.md gotchas, history 37).
- Simple, essential unit tests (e.g. each basic `get_available_quantity_*` case) stay separate, not consolidated, and go at the very top of whichever file owns the model (SKILL.md points 22-23).

## Where I stopped
**Done**, including an extended owner review pass that kept finding more
to cut after the suite was already green. All 68 archived tests triaged:
**13 dropped outright**, 1 mostly-redundant (new angle kept), the rest
kept/merged across **51 new tests** in `test_inventory_adjustment.py`
(most - new sections "Quant availability mechanics", "Quant CRUD &
constraints", "Quant merging & history", "In-date tracking",
"GS1 barcode", "Relocate wizard"), `test_move.py` (removal strategy +
caching during `_action_done`), `test_packing.py` (the least-packages
removal-strategy cluster, moved there from `test_move.py`), and
`test_lot_serial.py` (1 test). `common.py` grew `_enable_packages()`.
Full detail + the test-by-test table: `test_quant.md`.

Full history: 36 (cluster A), 37 (cluster A, continued), 38 (cluster B),
39 (clusters C-J + the bug-fixing round that followed), 40 (owner's
first post-review round: dropped `test_writing_location_on_a_duplicated_serial_quant_raises`,
`test_writing_package_false_on_an_inventory_mode_quant_raises_unless_unpacked`,
`test_to_date_quantity_ignores_consigned_stock`, and
`test_reserve_quantity_rounds_to_uom_precision_under_full_packaging`
outright; merged `test_quant_created_by_a_transfer_is_not_marked_inventory_set` /
`test_inventory_diff_quantity_stays_unset_after_a_normal_receipt`; an
overlap-check fork pass found one more merge candidate still open;
fixed a real bug found along the way - the two packaging-reserve-method
tests mutated `self.product.categ_id` in place, but that field has no
default and is `False` on the fixture, so the mutation was a silent
no-op - fixed by creating a dedicated `product.category` per test; moved
the least-packages cluster + its helpers to `test_packing.py` and
clarified `_generate_packaged_stock`'s ambiguous tuple signature into
explicit keyword dicts), 41 (owner caught two dropped exact-string
assertions in the GS1 barcode tests - restored, same literal expected
strings as the archive). Continuing straight after 41, still in the same
review: dropped `test_relocate_wizard_restricts_destination_packages_by_company`
(one of `test_relocate`'s 4 split-off tests - too advanced for the
wizard layer, belongs as a basic constraint on `stock.move.line`/
`stock.quant` instead), `test_inventory_adjustment_on_a_packaged_quant_sets_origin_and_destination_package`
(already covered by the basic quant unit tests), and
`test_inventory_quantity_auto_apply_works_without_a_lot` (same reasoning
- `inventory_quantity_auto_apply`'s own mechanism is already proven by
`test_inventory_report_mode_auto_applies_on_write`), and
`test_action_done_quants_cache_is_scoped_by_package_and_owner` (same
reasoning again - the cache's own scoping is already observable through
classic move/inventory usage, not worth spying on the internal cache
directly).

Full `/stock` tag verified: **247/247, 0 errors**, re-confirmed after this
latest cut. `archive/test_quant.py` deleted (`git rm`). Nothing left open
on this task besides the one flagged merge candidate from the overlap
check, which stays the owner's call.
