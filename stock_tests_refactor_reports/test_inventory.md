# `archive/test_inventory.py` + `archive/test_quant_inventory_mode.py` — triage log

Test-by-test record of what was decided for these two archived files together
(575 + 398 lines, 14 + 15 = 29 test methods, `TestInventory` and
`TestEditableQuant`). Done as one combined pass, not two separate ones - the
original coverage pass (see `00_MASTER_SUMMARY.md` §4) flagged them as "two
eras of the same feature" (direct quant CRUD / inventory-mode mechanics), and
they land in the same already-scaffolded bucket file anyway
(`test_inventory_adjustment.py`).

**⚠ Not yet reviewed.** Triaged solo end-to-end (same mode as
`test_move2.py`), verified against a real DB (full `/stock` tag 196/196
passing), but no one else has checked the keep/merge/drop calls below or
the new test bodies in `test_inventory_adjustment.py`/`test_scrap.py` yet.
Treat the decisions in this file as provisional until someone has.

Legend: **kept** (ported, usually renamed/simplified/consolidated) ·
**merged** (folded into another kept test) · **dropped** (not ported) ·
**moved** (kept, but in a different bucket file than `test_inventory_adjustment.py`).

## `archive/test_inventory.py` (`TestInventory`)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_inventory_1` | **merged** | into `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location` | "Count down to 0" is just the decrease-direction half of the basic apply mechanic - combined with the increase half into one test that shows both directions and the move's `location_id`/`location_dest_id` for each. |
| `test_inventory_2` | **merged** | into `test_adding_an_untracked_quant_alongside_a_tracked_products_lots` | The actual lesson here isn't "add a tracked product" (that's the basic mechanic, already covered) - it's that you can mix a lot-tracked quant and a lot-less one for the same serial-tracked product; kept that half, folded into the test built around exactly that point (from `test_inventory_4` below). |
| `test_inventory_3` | **kept (renamed)** | `test_inventory_quantity_over_one_for_a_single_serial_raises` | A serial number represents exactly one unit - a real, hard validation (`stock.quant.check_quantity()`), distinct from the softer "reusing a serial elsewhere" warning (see `test_sn_warning` below). |
| `test_inventory_4` | **kept (renamed)** | `test_adding_an_untracked_quant_alongside_a_tracked_products_lots` | See `test_inventory_2` above - this is where the real assertions (`_gather`/`_get_available_quantity` strict vs non-strict counts) lived. |
| `test_inventory_5` | **kept (renamed)** | `test_assigning_an_owner_through_an_inventory_adjustment` | Owner carry-over through an adjustment wasn't covered anywhere yet. |
| `test_inventory_6` | **kept (renamed, simplified)** | `test_inventory_adjustment_frees_and_restores_a_chained_moves_reservation` | Rewritten onto `common.py`'s `_create_move`/`_validate_move` instead of raw `stock.move.create()` + manual `_action_confirm()`/`_action_done()` calls; same lesson (counting less frees a downstream move's shortfall, counting it back in lets the next `_action_assign()` pick it up). |
| `test_inventory_7` | **kept (renamed)** | `test_duplicate_quants_merge_into_one_on_quant_tasks` | `_quant_tasks()`'s periodic dedup of literal duplicate quant rows had no coverage. |
| `test_inventory_counted_quantity` | **merged** | into the basic apply test and `test_requesting_a_count_marks_sibling_quants_in_the_same_location` | `inventory_quantity` resetting to 0 post-apply, and `inventory_quantity_set` toggling, fell out naturally once those were asserted directly where relevant instead of as a standalone test. |
| `test_inventory_request_count_quantity` | **kept (renamed)** | `test_requesting_a_count_marks_sibling_quants_in_the_same_location` | Real, distinct wizard-level feature (sibling-quant expansion for tracked products), unrelated to anything else here. |
| `test_inventory_outdate_1` | **kept (renamed)** | `test_outdated_inventory_count_opens_a_conflict_wizard` | Conflict-wizard resolution path - significant, no overlap elsewhere. |
| `test_inventory_outdate_2` | **kept (renamed)** | `test_outdated_inventory_count_auto_corrects_on_rewrite` | Complements outdate_1: the "just set it again" path instead of going through the wizard. |
| `test_inventory_outdate_3` | **dropped** | — | Zero-diff apply - doesn't assert anything (no move count, no outdate check) beyond what the basic apply test and the counted-quantity assertions already show. |
| `test_inventory_dont_outdate_1` | **kept (renamed)** | `test_inventory_count_conflict_is_scoped_to_its_own_product` | Shows the conflict detection is scoped correctly (an unrelated product's quant doesn't trigger it) - a real, non-obvious boundary on outdate_1's own feature. |
| `test_cyclic_inventory` | **kept (renamed, trimmed)** | `test_cyclic_inventory_dates` | Cleaned up (no `Form` for a plain writable `Integer` field, `_create_location` instead of raw `stock.location.create()`), same coverage (own-frequency date, overdue-count-already-passed clamp to tomorrow, annual-fallback with leap-day clamp, advancing the cycle on apply). |

## `archive/test_quant_inventory_mode.py` (`TestEditableQuant`)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_create_quant_1` | **merged** | into `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location` | Same basic "increase creates a move from the Inventory Loss location" lesson as `test_inventory_1`/`test_edit_quant_1`. |
| `test_create_quant_2` | **kept (renamed)** | `test_writing_inventory_quantity_on_an_existing_quant_updates_it_in_place` | Genuinely distinct, non-obvious mechanic: `create()` in inventory mode for an already-existing (product, location) redirects to updating that same quant - same record id back, not a duplicate. |
| `test_create_quant_3` | **dropped** | — | "`inventory_quantity` alone doesn't move `quantity` until applied" is implicit in the basic apply test's own before/after assertions. |
| `test_create_quant_4` | **merged** | into `test_setting_both_quantity_and_inventory_quantity_together_raises` | Only the `UserError` half (setting `quantity` and `inventory_quantity` together) was non-redundant; the rest repeats `test_create_quant_3`. |
| `test_edit_quant_1` | **merged** | into `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location` | Increase direction, same test as `test_inventory_1`/`test_create_quant_1`. |
| `test_edit_quant_2` | **merged** | into `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location` | Decrease direction, same test. |
| `test_edit_quant_3` | **dropped** | — | Not actually inventory-specific - `base.group_user` alone has read-only access to `stock.quant` project-wide (`ir.access.csv`), the same generic fact every test in this suite already assumes via `with_user(self.user_stock_manager)`. Not a real, distinct lesson about inventory adjustments. |
| `test_edit_quant_4` | **kept (renamed)** | `test_inventory_report_mode_auto_applies_on_write` | `inventory_quantity_auto_apply` (the inventory report's own quick-count column) applying immediately on write, with its own move-line history, is a real and otherwise-uncovered mechanic. |
| `test_edit_quant_5` | **kept (renamed)** | `test_inventory_adjustment_reason_becomes_the_moves_reference` | Simple, real, otherwise-uncovered behavior. |
| `test_sn_warning` | **kept (renamed)** | `test_reusing_a_serial_number_elsewhere_only_warns` | Complements `test_inventory_quantity_over_one_for_a_single_serial_raises`: reusing a serial *elsewhere* only warns, it isn't blocked - a genuinely different, non-overlapping rule from the hard "max 1 per serial per spot" one. |
| `test_revert_inventory_adjustment` | **kept (renamed)** | `test_reverting_an_inventory_adjustment_undoes_it` | `action_revert()` on an inventory move line had no coverage. |
| `test_multi_revert_inventory_adjustment` | **kept (renamed)** | `test_reverting_multiple_inventory_adjustments_undoes_each` | Complements the single-revert test (two cumulative adjustments, each reverted independently). |
| `test_revert_scrap_move` | **moved** | `test_reverting_a_scrap_restores_the_quantity` (`test_scrap.py`) | `action_revert()` is a shared mechanism, but exercised here through a scrap move, not an inventory one - belongs in the scrap-focused bucket file, not this one. |
| `test_set_inventory_quant_to_zero` | **kept (renamed)** | `test_setting_inventory_quantity_to_zero_deletes_the_quant` | `_unlink_zero_quants()`'s actual deletion of an emptied quant had no coverage. |
| `test_revert_inventory_package_quant` | **kept (renamed)** | `test_reverting_a_packaged_quants_adjustment_avoids_negative_quants` | Package-specific revert nuance (no negative quants, package ends up empty) - distinct from the plain, unpackaged revert tests. |

## Totals

Of the 29 archived tests across both files: **18 kept as their own new test
method in `test_inventory_adjustment.py`**, **1 more kept as its own new
test method but moved to `test_scrap.py` instead** (`test_revert_scrap_move`),
**7 merged** - several folded into an already-kept test as an extra
assertion rather than getting a combined test of their own - and **3
dropped** as redundant with the basic apply mechanic or with a generic,
already-everywhere-assumed ORM fact. 0 left open. (18 + 1 + 7 + 3 = 29.)

Net change to the suite: **20 new test methods** in
`test_inventory_adjustment.py` (`TestInventoryAdjustment`, fed from an
empty scaffold), **1 new test method** in `test_scrap.py`.

Non-obvious fixes made along the way (verified against a real DB, several
iterations before all green):
- `_update_available_quantity()` returns `(available_quantity, in_date)`,
  **not** a quant recordset - fetch the actual quant separately
  (`_gather(..., strict=True)`) when the test needs the record itself.
- `inventory_quantity_auto_apply`'s inverse only fires under
  `inventory_mode=True` context (`_is_inventory_mode()` checks for it
  explicitly) - `inventory_report_mode=True` alone isn't enough, need both
  stacked.
- `action_apply_inventory()` returns the conflict-wizard action dict when
  outdated, otherwise falls through to an implicit `None` - never `True`.
- Writing `group_ids` on a user (even via a test helper like
  `user_stock_manager`) needs `.sudo()` - the acting test user otherwise
  lacks `res.users` write access, same generic restriction as everywhere
  else in the suite.
- A chain of two moves needs `(move_a + move_b)._action_confirm()`
  called together *before* validating the first one, or the second move
  never leaves `'draft'` - `_validate_move()` only confirms the move it's
  given, not its whole downstream chain.
- `stock.inventory.conflict`'s wizard needs `stock.group_stock_manager`
  access - build its `Form` via `Form.from_action(self.env(user=...), action)`
  under the manager user, same pattern `common.py`'s own
  `_process_backorder_wizard()` already uses, rather than constructing it
  from the model directly under the class's default restricted user.

Verified: all 21 new/changed tests (20 in `test_inventory_adjustment.py`,
1 in `test_scrap.py`) pass in isolation; full `/stock` tag
**195/195 passing, 0 errors** (up from 175).
