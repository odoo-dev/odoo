# `archive/test_inventory.py` + `archive/test_quant_inventory_mode.py` — triage log

Test-by-test record of what was decided for these two archived files together
(575 + 398 lines, 14 + 15 = 29 test methods, `TestInventory` and
`TestEditableQuant`). Done as one combined pass, not two separate ones - the
original coverage pass (see `00_MASTER_SUMMARY.md` §4) flagged them as "two
eras of the same feature" (direct quant CRUD / inventory-mode mechanics), and
they land in the same already-scaffolded bucket file anyway
(`test_inventory_adjustment.py`).

**✓ Reviewed.** Originally triaged solo end-to-end (same mode as
`test_move2.py`); since reviewed, with several corrections applied along
the way - see the Follow-up sections below for exactly what changed.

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
| `test_inventory_6` | **kept (renamed, simplified, moved)** | `test_inventory_adjustment_frees_and_restores_the_ships_reservation` (`test_move.py`, `TestStockMoveMultiStepPull`) | First ported into this file, onto `common.py`'s `_create_move`/`_validate_move` with a hand-wired two-move chain instead of the archive's raw `stock.move.create()` + manual `_action_confirm()`/`_action_done()` calls. User then asked to move it into `TestStockMoveMultiStepPull` instead - rewritten again onto that class's own real pull chain (`self._sell()`, genuinely linked pick→ship) rather than a hand-wired one, consistent with that class's whole point. Same lesson throughout: counting less frees a downstream move's shortfall, counting it back in lets the next `_action_assign()` pick it up. |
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
| `test_create_quant_4` | **merged** | into `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location` (via `test_setting_both_quantity_and_inventory_quantity_together_raises`, itself later folded in - see Follow-up below) | Only the `UserError` half (setting `quantity` and `inventory_quantity` together) was non-redundant; the rest repeats `test_create_quant_3`. |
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
One of the 18 (`test_inventory_6`) later moved out of
`test_inventory_adjustment.py` too, on review - see "Follow-up: moved..."
below - leaving that file at 19, not 20.

Net change to the suite, as things stand now: **19 new test methods** in
`test_inventory_adjustment.py` (`TestInventoryAdjustment`, fed from an
empty scaffold), **1 new test method** in `test_scrap.py`, **1 new test
method** in `test_move.py`'s `TestStockMoveMultiStepPull`.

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

## Follow-up: strengthening the basic apply test

User, on review of `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location`
(the test combining `test_inventory_1`/`test_create_quant_1`/`test_edit_quant_1`/`test_edit_quant_2`):
two gaps. (1) The test seeded its starting quant with a plain `quantity: 12`
set directly, outside inventory mode - which never exercises
`test_create_quant_1`'s own real scenario, a quant that doesn't exist yet,
*created* straight from a count. Fixed: the quant is now created via
`with_context(inventory_mode=True)` with only `inventory_quantity: 12` set
(no pre-existing `quantity`), then `action_apply_inventory()` is called
explicitly and asserted to actually produce the quant's first quantity and
its first move - "quant creation [that stages a count] should create some
move, once applied" is now directly verified, not just assumed. (2) Each
subsequent `action_apply_inventory()` call (the increase, then the
decrease) now explicitly asserts `len(...) == 1` on the newly-created
move - previously only location fields were checked, never that a
*distinct new* move actually appeared each time rather than nothing or a
reused one. Verified: passes in isolation; full `/stock` tag **197/197
passing, 0 errors** (test-neutral change - same test, no new methods).

## Follow-up: restoring `_gather`/`_get_available_quantity` coverage in `test_adding_an_untracked_quant_alongside_a_tracked_products_lots`

User, on review: this test (combining `test_inventory_2`/`_4`) had dropped
the archived `test_inventory_4`'s own rich `_gather()`/`_get_available_quantity()`
assertions (strict vs. non-strict, with and without `lot_id`) in favor of
a single `_check_inventory()` call - asked to restore them "as before".
Added back all 6: `_get_available_quantity(..., lot_id=lot, strict=False)`
== 11 (lot is just a hint, non-strict counts everything); `strict=True`
with no `lot_id` == 10 (matches only the untracked quant); the bare
default == 11; `_gather(..., strict=True)` with no `lot_id` has exactly
1 result; `_gather(...)` with no `lot_id`/non-strict has 2.

The 6th, `_gather(..., lot_id=lot, strict=True)` isolating just the
lot-tracked quant, initially carried over the archive's own
`.filtered(lambda q: q.lot_id)` - User: "should not use a filter". Removed
it and reran: **failed**, `2 != 1`. Read `_get_gather_domain()`: its own
`lot_id` domain is `'in', [False, lot_id.id if lot_id else False]` in
*both* strict and non-strict mode - untracked (`lot_id=False`) stock is
always included as a candidate by design, even under `strict=True`. So
the filter isn't archive-era cruft, it's load-bearing - the only way to
isolate just the lot-tracked quant. Restored it (as `.filtered('lot_id')`,
tidier than the archive's own lambda), reported the real behavior back to
User rather than silently dropping it. User then asked to drop the
explanatory comment that came with the restored filter (kept the code,
removed the comment). Verified: passes in isolation; full `/stock` tag
**197/197 passing, 0 errors**.

## Follow-up: moved `test_inventory_adjustment_frees_and_restores_a_chained_moves_reservation` into `test_move.py`'s `TestStockMoveMultiStepPull`

User: "move [it] in test_move in the multistep pull class." Its own hand-wired
two-move chain (`stock_location -> pack_location -> customer_location`,
linked by setting `move_dest_ids` by hand) is exactly the kind of setup
`TestStockMoveMultiStepPull` exists to replace with the real thing - that
class's own `setUpClass` already builds a genuine, fully-linked pick→ship
pull chain via `self._sell()`. Rewritten onto that real chain instead of
relocated as-is: renamed `test_inventory_adjustment_frees_and_restores_the_ships_reservation`,
reserves/counts at `self.output_location` (where the ship actually draws
from) rather than a throwaway `Pack` location, and follows that class's
own established idiom for finishing the pick
(`pick.quantity = 10; pick.picked = True; pick.picking_id._action_done()`)
instead of `common.py`'s generic `_validate_move()`. Same lesson as
before: counting less than what's reserved frees exactly the shortfall
(partially available), counting it back in gets picked up on the next
`_action_assign()`. `test_inventory_adjustment.py` now 19 tests (was 20);
`test_move.py`'s `TestStockMoveMultiStepPull` now 7 (was 6), `test_move.py`
87 tests total (was 86). Verified: passes in isolation; full `/stock`
tag **197/197 passing, 0 errors** (net unchanged - pure relocation).

## Follow-up: added `test_outdated_inventory_count_opens_a_conflict_wizard_keep_difference`

Sibling to `test_outdated_inventory_count_opens_a_conflict_wizard` (ported
from `test_inventory_outdate_1`) - that one exercises
`action_keep_counted_quantity()` (reasserts the absolute counted number);
this new one exercises the wizard's other action,
`action_keep_difference()` (reapplies the original shortfall - the gap
between what was counted and what was expected at the time - on top of
whatever the quant actually is now), which had no coverage at all.
Not archive-derived - added directly, not from any archived test.
`test_inventory_adjustment.py` now 20 tests. Verified: passes in
isolation; full `/stock` tag **198/198 passing, 0 errors** (up from 197).

## Follow-up: dropped `test_setting_both_quantity_and_inventory_quantity_together_raises`, folded into the basic apply test

User: "drop test_setting_both_quantity_and_inventory_quantity_together_raises
no real value", then "or just merge it in an existing test" - merged
rather than dropped outright. Its one real assertion (creating a quant
with both `quantity` and `inventory_quantity` set together, in inventory
mode, raises `UserError`) folded into
`test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location`
as one more step at the end, since both tests already exercise the same
inventory-mode `create()` path. First attempt at folding it in used
`quant.with_context(inventory_mode=True).write({'quantity': ..., 'inventory_quantity': ...})`
on the already-existing quant - caught before verifying further that this
would have been a silently-broken assertion: `_get_forbidden_fields_write()`
(the list `write()` itself checks in inventory mode) is
`['product_id', 'location_id', 'lot_id', 'package_id', 'owner_id']` -
`quantity` isn't in it, so a `write()` with both fields would never
actually raise. The real check (`create()`'s own inventory-mode branch,
lines ~304-306 of `stock_quant.py`) only fires on `create()`, not
`write()` - fixed to use a fresh `create()` call instead, matching the
original test's own mechanism. `test_inventory_adjustment.py` now 19
tests (was 20). Verified: passes in isolation; full `/stock` tag
**197/197 passing, 0 errors** (net unchanged from before the sibling test
was added - one added, one merged away).

## Follow-up: message-content assertion, naming convention, helper/file cleanups, and a revived zero-diff test

Several smaller corrections from User, in one batch:

- **`test_reusing_a_serial_number_elsewhere_only_warns` - assert the
  actual message, not just that *a* warning exists.** Was
  `self.assertTrue(warning); self.assertIn('warning', warning)` -
  strengthened to check the real text from `_check_serial_number()`
  (`stock_quant.py`): `f'The Serial Number ({serial.name}) is already
  used in location(s)'` plus the original stock location's own
  `display_name`, so a future change to this message - or to which
  locations it lists - would actually be caught.
- **Naming convention, applied broadly**: "when you create a lot for a
  product tracked by serial number, use the naming `serial` rather than
  `lot`" - a `stock.lot` record is the same model either way, but the
  variable name (and, where it was literally `'lot1'`/`'lot2'` etc., the
  record's own `name` field too) should match which *kind* of tracking
  is actually in play. Renamed throughout every currently-active file
  that creates a `stock.lot` for `self.product_serial`:
  `test_inventory_adjustment.py` (4 tests), `test_lot_serial.py` (4
  tests), `test_scrap.py` (1 test), `test_move.py` (8 tests) - `lot`/
  `lot1`/`lot2`/... → `serial`/`serial1`/`serial2`/..., leaving every
  genuinely `product_lot`-tracked case (a real lot, not a serial) named
  `lot` as before. No behavior change anywhere - pure rename.
- **`common.py`: merged `_create_scrap()` and `_scrap()` into one
  `_scrap(..., validate=True)`** (same `validate=` convention
  `_receipt`/`_deliver`/`_in_move`/`_out_move` already use) instead of
  two separate helpers, one of which was just the other's non-committing
  half. The 3 call sites that needed the non-committing form now pass
  `validate=False` explicitly.
- **Renamed `test_packaging.py` → `test_packing.py`** (and
  `TestPackaging` → `TestPacking`), per User: "to avoid confusion between
  package and packaging" - this file is entirely about `stock.package`/
  `action_put_in_pack()` ("packing" operations), nothing to do with
  `product.packaging`. Done via `git mv` to preserve history; updated
  `tests/__init__.py`'s import. Checked for stray references
  project-wide first - none (a same-named file in `sale_stock` is
  genuinely about `product.packaging` tours, unrelated).
- **Dropped unnecessary `with_user(self.user_stock_manager)` on
  `stock.package`/`stock.quant` creation.** User noticed one instance and
  asked "a user can't create a stock.package?" - checked
  `ir.access.csv`: `access_stock_package_stock_user` already grants
  `stock.group_stock_user` full `crud` on `stock.package`, and
  `access_stock_quant_user` grants the same group `cru` on `stock.quant`
  - every test class here already has that group via
  `_test_user_groups`, so the elevation was unnecessary ceremony, not a
  real requirement. Removed it from 5 `stock.package.create()` calls
  (`test_inventory_adjustment.py`, `test_move.py`, 3× in
  `test_warehouse_routing.py`) and then, on User's follow-up ("Same for
  the quant. I think the user can do everything by default"), from every
  `stock.quant.create()`/`.search()` call using it too (~23 occurrences
  across `test_inventory_adjustment.py`, `test_move.py`,
  `test_warehouse_routing.py`) - verified by actually stripping them all
  and running the full `/stock` tag rather than assuming, since a wrong
  guess here would silently break tests expecting a later, real fix.
- **New test: `test_counting_the_same_quantity_still_leaves_a_zero_quantity_move_as_a_record`.**
  User: "do a test that applies an inventory with the same quantity than
  before and ensures it creates a stock.move.line with 0 that just
  notifies an inventory has been made." Checked `_apply_inventory()`
  first rather than assuming: it unconditionally creates a move for
  every quant in `self` (the `else` branch when
  `inventory_diff_quantity <= 0`, which covers exactly-0 too), except
  under the special `from_inverse_qty` context (a different entry point
  this suite doesn't use) - so a same-as-before count really does leave
  a 0-quantity, `'done'` move line behind as a record, not silently
  no-op. This is the same lesson the archived `test_inventory_outdate_3`
  was getting at, dropped earlier in this file's own triage for not
  actually asserting anything about move creation - now properly
  covered, from the angle that matters. `test_inventory_adjustment.py`
  now 20 tests (was 19).

Verified: full `/stock` tag **198/198 passing, 0 errors** (up from 197 -
net +1 for the new zero-diff test; everything else in this batch was
either a pure rename/refactor or a stronger assertion on an existing
test, test-count-neutral).
