# `archive/test_quant.py` — triage log

Test-by-test record of what was decided for this archived file (1921 lines,
68 test methods across `TestStockQuant` and `TestStockQuantRemovalStrategy`).
Task: `triage-quant`. Split by topic per that task's notes: removal-strategy
tests land in `test_move.py` (bucket 2), everything else `stock.quant`-related
— including this cluster's core `_get_available_quantity`/
`_update_available_quantity` mechanics — in `test_inventory_adjustment.py`
(bucket 5): per owner's correction, `stock.quant` in general now maps to the
inventory-adjustment bucket, not the move bucket, even for mechanics that
predate any move/reservation involvement. Placed as the file's very first
section (owner's request: simple, essential unit tests belong at the top).

**✓ Done — file fully triaged, `archive/test_quant.py` deleted.** 68/68
archived tests decided; full `/stock` tag verified green (258/258, 0
errors) after the final fixes. See history 36-39 for the full story
(36-37: clusters A+B, cluster-by-cluster with the owner; 39: clusters C-J,
a solo pass per the owner's "do all the clusters, I will review all at
once" + the bug-fixing saga that followed).

Legend: **kept** (ported, usually renamed/simplified/consolidated) ·
**merged** (folded into another kept test) · **dropped** (not ported).

## Cluster A: available quantity mechanics (`TestStockQuant`)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_get_available_quantity_1` | **kept (renamed)** | `test_get_available_quantity_with_a_single_quant` | Basic, essential case - kept as its own small test rather than folded in, per owner's call (simple tests covering a basic/essential mechanic stay separate, not consolidated). |
| `test_get_available_quantity_2` | **kept (renamed)** | `test_get_available_quantity_sums_across_multiple_quants` | Same reasoning. |
| `test_get_available_quantity_3` | **kept (renamed)** | `test_get_available_quantity_clamps_a_net_negative_to_zero` | Same reasoning. |
| `test_get_available_quantity_4` | **kept (renamed)** | `test_get_available_quantity_with_no_quants_is_zero` | Same reasoning. |
| `test_get_available_quantity_5` | **kept (renamed)** | `test_get_available_quantity_subtracts_reserved_per_quant` | Same reasoning. |
| `test_get_available_quantity_6` | **kept (renamed)** | `test_get_available_quantity_allow_negative_shows_the_real_deficit` | Same reasoning. |
| `test_get_available_quantity_7` | **kept (renamed)** | `test_get_available_quantity_for_a_lot_filters_by_lot` | Not a duplicate of 6 - exercises `_get_available_quantity`'s *other* code branch (the tracked-product, per-lot dict, not the plain float sum), with `lot_id=` + `allow_negative=` together. No existing test covered that branch with both. |
| `test_get_available_quantity_8` | **kept (renamed)** | `test_non_storable_products_have_no_available_quantity` | Distinct, real behavior: a consumable always reads 0, and `_update_available_quantity` raises (`check_product_id` constraint) rather than silently doing nothing. |
| `test_get_available_quantity_9` | **dropped** | — | Premise doesn't hold: both `_get_available_quantity` and `_update_available_quantity` do `self = self.sudo()` as their first line (verified by reading `stock_quant.py`), so they succeed for *any* authenticated user regardless of group - there's no access boundary here to test. |
| `test_increase_available_quantity_1` | **merged** | into `test_update_available_quantity_creates_a_quant_from_scratch` | Positive-delta half of "create from nothing", paired with the decrease test's negative-delta half. |
| `test_increase_available_quantity_2` | **merged** | into `test_update_available_quantity_reuses_an_existing_quant` | Increase-direction half of "updates in place, doesn't fragment into a new row". |
| `test_increase_available_quantity_3` | **dropped** | — | Dead code: creates a brand-new, empty `stock.location`, then searches for a pre-existing quant *at that just-created location* and `skipTest()`s if none found - structurally impossible to find one, so this always self-skips in any environment, not just "no demo data" as its own docstring claims. |
| `test_increase_available_quantity_4` | **dropped** | — | Same sudo-bypass issue as `test_get_available_quantity_9`. |
| `test_increase_available_quantity_5` | **kept (renamed, simplified, corrected)** | `test_get_available_quantity_aggregates_sublocations_unless_strict` | Dropped the redundant symmetric repeat with a second product (same mechanism tested twice) and renamed the sublocation `child_loc` (single-sublocation naming convention, decision `test-naming`). First draft asserted the sublocation's quant was independent of its parent's - wrong, caught by the real-DB run (`2.0 != 1`): `_get_gather_domain()`'s non-strict branch uses `location_id 'child_of' location_id.id`, so a parent location's available quantity aggregates its sublocations by default; `strict=True` is what isolates the exact location. Rewritten to assert the real (and more interesting) behavior. |
| `test_increase_available_quantity_6` | **merged** | into `test_quants_and_view_locations_are_incompatible` | One direction of the view-location constraint, paired with its inverse (7) into one test. |
| `test_increase_available_quantity_7` | **merged** | into `test_quants_and_view_locations_are_incompatible` | Other direction of the same constraint. |
| `test_decrease_available_quantity_1` | **merged** | into `test_update_available_quantity_creates_a_quant_from_scratch` | Negative-delta half, paired with the increase test. |
| `test_decrease_available_quantity_2` | **merged** | into `test_update_available_quantity_reuses_an_existing_quant` | Decrease-direction half. |
| `test_decrease_available_quantity_3` | **dropped** | — | Same dead-code reasoning as `test_increase_available_quantity_3`. |
| `test_decrease_available_quantity_4` | **kept (renamed, corrected)** | `test_update_available_quantity_quant_survives_reaching_zero` | Real lesson, but the archived docstring's premise is stale: it claims decreasing to 0 *deletes* the quant. Verified on a real DB (throwaway probe, not assumed) that it doesn't - `_update_available_quantity` leaves the row at 0/0; deletion is a separate, deferred batch operation (`_unlink_zero_quants()`, perf optimization per its own docstring). Rewritten to assert the actual current behavior instead of the archived claim; dropped the demo-user angle (same sudo-bypass issue). |

4 dropped (`get_available_quantity_9`/`increase_3`/`increase_4`/`decrease_3`),
4 merged into 2 paired tests (`create_a_quant_from_scratch`,
`reuses_an_existing_quant`), 2 merged into `test_quants_and_view_locations_are_incompatible`,
6 kept standalone (renamed, one per basic `get_available_quantity_*` case -
owner's call: keep these separate even though simple, since each covers a
basic/essential mechanic), 1 kept standalone (`for_a_lot_filters_by_lot`),
1 kept standalone (`non_storable_products_have_no_available_quantity`), 1
kept standalone (renamed + simplified + corrected, the sublocation-
aggregation test), 1 kept standalone (renamed + corrected, the
survives-reaching-zero test) = **20 archived -> 13 new tests** in
`test_inventory_adjustment.py`'s `TestInventoryAdjustment`, as the file's new
first section, "Quant availability mechanics". Full `/stock` tag verified
both before and after the move: 211/211, 0 errors.

## Cluster B: reserved quantity mechanics (`TestStockQuant`)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_increase_reserved_quantity_1` | **merged** | into `test_update_reserved_quantity_on_a_single_quant` | Increase-direction half, paired with the decrease test onto one quant. |
| `test_increase_reserved_quantity_2` | **kept (renamed, corrected)** | `test_update_reserved_quantity_only_touches_one_quant_at_a_time` | The archived version only checked the available-quantity *aggregate* across two quants, which comes out right regardless of mechanism (it's a plain sum) - it never actually looked at each quant's own `reserved_quantity`. Verified on a real DB (not assumed) that `_update_reserved_quantity` only ever locks and updates ONE quant (`try_lock_for_update(limit=1)` in `_update_available_quantity`), never distributing across several - rewritten to assert that directly, a genuinely non-obvious fact the old test's aggregate-only check could pass under a wrong mental model ("reservation is distributed proportionally"). |
| `test_increase_reserved_quantity_3` | **dropped** | — | Same lesson as `increase_2` with bigger numbers and pre-existing partial reservations on 4 quants instead of 2 - doesn't add a qualitatively different case once `increase_2` asserts the real (single-quant) mechanism directly. |
| `test_increase_reserved_quantity_4` | **kept (renamed, corrected)** | `test_update_reserved_quantity_is_not_blocked_by_a_lack_of_availability` | The archived assertion `self.assertFalse(reserved_quants)` is trivially true for any input - `_update_reserved_quantity()`'s docstring claims `:return: available_quantity` but its body has no `return` statement at all, so it always evaluates to `None`. Verified on a real DB that reserving beyond what's available isn't blocked either: it pushes whichever quant it touches further into negative territory (`reserved_quantity` 7->17 on a quant with `quantity=5`), while the default clamp-to-zero on `_get_available_quantity()` makes the aggregate read unchanged (`0.0`) even though the real number went to `-10.0` (visible only with `allow_negative=True`). Rewritten around this real, previously-unasserted lesson instead of the broken assertion. |
| `test_increase_reserved_quantity_5` | **kept (renamed, corrected)** | `test_update_reserved_quantity_creates_a_phantom_quant_from_nothing` | Same broken `assertFalse(None)` issue as `increase_4`. Verified on a real DB that reserving against a location with zero quants doesn't refuse or no-op - it creates a brand new quant at `quantity=0`, `reserved_quantity=<requested>`, out of thin air. Rewritten around this real lesson. |
| `test_decrease_reserved_quantity_1` | **merged** | into `test_update_reserved_quantity_on_a_single_quant` | Decrease-direction half. Its own `strict=True` argument is silently dropped - `_update_reserved_quantity()` accepts a `strict` kwarg but never passes it through to `_update_available_quantity()` - not worth preserving in the new test since it has no observable effect. |

6 archived -> 4 new tests (2 merged into 1 paired test, 2 kept+corrected
around real architectural facts the archived versions never actually
verified, 1 dropped, 1 kept+corrected). All 4 land in
`test_inventory_adjustment.py`'s "Quant availability mechanics" section,
right after cluster A's tests.

## Clusters C-J: solo pass (owner's request, decision `solo-full-file-triage`)

Done as one continuous solo pass over the remaining 42 tests (owner: "do all
the clusters, I will review all at once"), not cluster-by-cluster with
check-ins. The original clustering (see earlier message in this task)
undercounted cluster C by one test (8, not 7 - `test_quant_in_date_3` and
`test_in_date_4` turned out to be removal-strategy tests using in-date as
the differentiator, not plain in-date bookkeeping, so they're grouped with
removal strategy below instead); the breakdown here reflects what each test
actually does, not the original approximate cluster letters.

All land in `test_inventory_adjustment.py` unless noted otherwise. New
sections added (in file order): "Quant CRUD & constraints", "Quant merging &
history", "In-date tracking", "GS1 barcode", "Relocate
wizard" - plus two tests folded into the existing "Tracking" section, two
into "Applying an adjustment". In `test_move.py`: new tests added to the
existing "In-date / removal strategy" and "UoM conversion" sections, plus a
new "Caching during `_action_done`" section at the end of `TestStockMove`,
and two new private helpers on that class (`_set_least_packages_strategy`,
`_generate_packaged_stock`) for the least-packages cluster - demand-driven,
scoped to that class since nothing else needs them.

### Quant CRUD & constraints

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_copy_quant` | **kept (renamed)** | `test_quants_cannot_be_copied` | Basic, essential - a quant represents a real count, duplicating one is never allowed. |
| `test_lot_of_product_different_from_quant` | **kept (renamed)** | `test_lot_of_product_different_from_quant_raises` | Real data-integrity constraint (`check_lot_id`), simple, no overlap. |
| `test_quant_display_name` | **kept (renamed)** | `test_quant_display_name_includes_the_lot_when_tracked` | Display-name semantics, untouched elsewhere. |
| `test_update_quant_with_forbidden_field` | **dropped** | — | Owner's call: don't protect the duplicated-serial-relocation usecase; the test (and the constraint path it exercised) isn't worth keeping. |
| `test_update_quant_with_forbidden_field_02` | **dropped** | — | Owner's call: same reasoning as its sibling above - not worth protecting. |
| `test_quant_creation` | **merged** | into `test_quant_created_by_a_transfer_is_not_marked_as_an_inventory_count` | `inventory_quantity_set` should stay `False` for a quant touched by an ordinary transfer, not just the inventory-count UI. Owner's call: merged with its sibling below - same receipt setup, same quant, both assertions fit one test. |
| `test_diff_unset_after_create` | **merged** | into `test_quant_created_by_a_transfer_is_not_marked_as_an_inventory_count` | Same spirit, for `inventory_diff_quantity`. |
| `test_access_rights_1` | **kept (renamed, rewritten)** | `test_quant_access_rights_cru_no_unlink` | Directly confirms this session's own finding (history 36/37): `stock.group_stock_user` has `cru` but no `unlink` on `stock.quant`; a user with no stock group at all gets `AccessError` on create/write. Rewritten onto a locally-created no-access user instead of the archive's own `demo_user` fixture (doesn't exist in the new suite). |

### Quant merging & history

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_unpack_and_quants_merging` | **kept (renamed)** | `test_unpacking_merges_with_an_existing_on_hand_quant` | `_merge_quants()`'s raw-SQL merge on unpack, no existing coverage. |
| `test_unpack_and_quants_history` | **kept (renamed)** | `test_unpacking_preserves_the_quants_move_history` | Regression guard: history must survive unpacking. |
| `test_clean_quant_after_package_move` (from `TestStockQuantRemovalStrategy`) | **kept (renamed, reclassified)** | `test_clean_quant_after_package_move` | Its real topic is quant cleanup after a full package delivery, not removal-strategy selection (the class it lived in only happened to also configure a removal strategy) - placed here instead of `test_move.py`. |

### In-date tracking

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_quant_in_date_1` | **merged** | into `test_update_available_quantity_returns_the_new_total_and_sets_in_date` | Create-from-nothing half of the return-value check. |
| `test_quant_in_date_1b` | **merged** | into the same test | Accumulate-onto-existing half. |
| `test_quant_in_date_2` | **kept (renamed)** | `test_update_available_quantity_sets_in_date_for_a_tracked_quant` | Same return-value shape, tracked product - kept separate (same "basic/essential, keep separate" call as cluster A). |
| `test_quant_in_date_5` | **kept (renamed)** | `test_merging_a_lot_at_different_times_keeps_the_earliest_in_date` | Real, distinct: merge keeps the *earliest* `in_date`, not the latest or the sum. |
| `test_in_date_6` | **kept (renamed)** | `test_in_date_resets_when_a_quant_is_recreated_after_being_fully_depleted` | Real, otherwise-uncovered: a fresh quant after full depletion gets today's date, nothing stale carries over. |
| `test_to_date_consignment` | **dropped** | — | Owner's call on review: the ported test didn't actually exercise consignment filtering - it only checked `qty_available` at a `to_date` before the receipt even happened, which is `0` regardless of the `owners` filter. Not worth keeping as written. |

### Removal strategy (`test_move.py`, "In-date / removal strategy" + "UoM conversion" sections)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_quant_in_date_3` | **kept (renamed, moved)** | `test_fifo_removal_strategy_picks_the_earliest_in_date_lot` | Really a removal-strategy test (FIFO uses `in_date` as the tiebreaker) despite its archived name/cluster. |
| `test_in_date_4` | **kept (renamed, moved)** | `test_lifo_removal_strategy_picks_the_latest_in_date_lot` | Same reclassification, LIFO. |
| `test_closest_removal_strategy_tracked` | **kept (renamed)** | `test_closest_location_removal_strategy_picks_the_nearer_lot` | Real, distinct strategy, no overlap. |
| `test_closest_removal_strategy_untracked` | **kept (renamed)** | `test_closest_location_removal_strategy_picks_the_nearer_quant` | Same strategy, untracked/direct `_get_reserve_quantity` call. |
| `test_quant_rounding` | **dropped** | — | Owner's call on review: the ported test tested nothing specific - it queried `_get_reserve_quantity()` with `packaging_uom_id` set to the product's own base UoM (not an actual packaging), so there was no real rounding case being exercised. |
| `test_forced_full_packaging_reservation` | **kept (renamed)** | `test_full_packaging_reservation_only_reserves_whole_packs` | Rescaled from a 12-unit "dozen" packaging to the suite's existing `uom_pack_6` fixture instead of adding a new shared UoM. |
| `test_reserve_fractional_qty` | **kept (renamed, moved to "UoM conversion")** | `test_serial_tracked_product_cannot_reserve_a_fractional_quantity` | UoM-rounding-for-serial-tracking edge case, fits that section better than removal strategy. |

### Removal strategy: least-packages (`test_packing.py`, `TestPacking`, new private helpers)

Moved from `test_move.py` to `test_packing.py` on the owner's own call: this
cluster is inherently about packages (whole-package preference, A*-search
over package combinations), so it belongs with the rest of the packaging
tests rather than the general moves file. `_set_least_packages_strategy()`
and `_generate_packaged_stock()` moved with it.

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_least_package_removal_strategy_priority_to_package` | **kept (renamed)** | `test_least_packages_strategy_prefers_a_whole_matching_package` | Real A*-search behavior, no overlap. |
| `test_least_package_removal_strategy_simple_usecase` | **kept (renamed)** | `test_least_packages_strategy_picks_the_minimal_set_of_packages` | Same. |
| `test_least_package_removal_strategy_not_possible` | **kept (renamed)** | `test_least_packages_strategy_falls_back_to_the_best_leaf_when_no_exact_match` | Same. |
| `test_least_package_removal_strategy_not_enough` | **kept (renamed)** | `test_least_packages_strategy_returns_everything_when_stock_is_short` | Same. |

### GS1 barcode

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_quant_gs1_barcode` | **kept (renamed, adapted fixtures)** | `test_quant_gs1_barcode_and_aggregate_batching` | Specific, deliberate formatting logic - kept close to the original assertions (exact strings are the point), only product/lot creation adapted to current helpers. |
| `test_quant_aggregate_barcode` | **kept (renamed, adapted fixtures)** | `test_gs1_barcode_falls_back_for_non_gs1_compliant_barcodes` | Companion "else" branch (non-GS1-compliant product barcodes). |

### Relocate wizard

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_relocate` | **split into 3 focused tests, 1 of the split-off dropped on review** | `test_relocate_wizard_assigns_a_package_to_a_quant`, `test_relocate_wizard_moves_a_packed_quant_to_a_new_location`, `test_relocate_wizard_flags_an_incomplete_package_as_partial` | The archived test bundled 5+ distinct scenarios (assign package, move location, partial-package detection, multi-company domain restriction, cross-company block) into one 100+ line method - split per the "one lesson per test" / clean-rewrite convention (point 6), not ported as a monolith. The multi-company angle was initially split out as its own test, `test_relocate_wizard_restricts_destination_packages_by_company`, but dropped on review: owner's call - too advanced a scenario for the wizard layer, that restriction belongs as a basic constraint on `stock.move.line`/`stock.quant` instead, not something to prove through a multi-company wizard test. |
| `test_relocate_reserved_entire_package` | **kept (renamed)** | `test_relocate_wizard_keeps_a_reserved_package_reserved` | Distinct reservation-safety angle, kept as its own test. |
| `test_reservation_preserved_after_relocation` | **kept (renamed)** | `test_relocating_preserves_each_deliverys_own_reservation_share` | Complements the above: two deliveries' own shares survive relocation without reshuffling. |
| `test_inventory_adjustment_package` | **dropped (on second review)** | — | First ported (and moved to "Applying an adjustment") as `test_inventory_adjustment_on_a_packaged_quant_sets_origin_and_destination_package`, then dropped: owner's call - the package-on-the-move-line mechanics it checked are already covered by the basic quant unit tests, not worth a dedicated adjustment-level test on top. |
| `test_set_inventory_no_property_stock_inventory` | **kept (renamed, moved to "Applying an adjustment")** | `test_zeroing_out_inventory_falls_back_to_the_default_loss_location_when_unset` | Same section as the related `test_setting_inventory_quantity_to_zero_deletes_the_quant`. |

### Reservation & tracked/untracked interaction (folded into existing "Tracking" section)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_mix_tracked_untracked_1` | **mostly merged, new angle kept** | `test_reserving_against_a_specific_lot_does_not_touch_the_untracked_quant` | Its strict/non-strict mixing assertions duplicate `test_adding_an_untracked_quant_alongside_a_tracked_products_lots` (already restored earlier this project); the one genuinely new angle - reserving strictly against one lot doesn't touch a sibling untracked quant - kept as its own small test. |
| `test_set_on_hand_quantity_tracked_product` | **dropped (on second review)** | — | First ported as `test_inventory_quantity_auto_apply_works_without_a_lot`, then dropped: owner's call - `inventory_quantity_auto_apply`'s own write-applies-immediately mechanism is already proven by `test_inventory_report_mode_auto_applies_on_write`; this one's only marginal addition (a tracked product's quant not carrying a lot) isn't worth a dedicated test on top. |
| `test_change_tracking_1` | **kept (renamed, moved to `test_move.py`)** | `test_making_a_product_storable_retroactively_reserves_an_already_set_move` | Missed entirely on the first pass through the file (caught afterward by diffing every archived test name against everything documented, not assumed complete). Real, distinct lesson: flipping a product from consumable to storable *after* an already-confirmed move's quantity is set retroactively creates the matching reserved quant - the move's state catches up, it isn't stuck consumable-shaped forever. Placed in `test_move.py`'s "Availability / reservation (cont'd)" section (reservation-state mechanics, not inventory-adjustment territory). |

### Caching during `_action_done` (`test_move.py`, end of `TestStockMove`)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_action_done_quants_cache_scope` | **dropped (on second review)** | — | First ported as `test_action_done_quants_cache_is_scoped_by_package_and_owner`, then dropped: owner's call - the cache's own package/owner scoping behavior is already observable through classic move and inventory usage (the quant counts it ends up with), not worth a dedicated internal-cache-spying test of its own. |
| `test_quant_cache_for_packages` | **kept (renamed, simplified)** | `test_a_new_move_does_not_disturb_an_already_reserved_lots_quant` | Owner's call: the original (3 products, 2 packages, an entire-pack-transfer wizard) was overbuilt for the point being made - a reservation is never impacted by a new, unrelated move. Rewritten onto a plain FIFO-on-serial scenario: one delivery reserves the older lot, a second delivery confirms and reserves the other lot, and the first reservation is asserted untouched. |

### Moved to `test_lot_serial.py`

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_serial_constraint_with_package_and_return` | **kept (renamed, moved)** | `test_returning_and_re_receiving_the_same_serial_does_not_raise` | Fundamentally about serial mechanics around returns, not quant counting - belongs with the other serial tests, not inventory adjustment. |

### Dropped

| Original name | Status | Why |
|---|---|---|
| `test_action_done_1` | **dropped** | A smoke-test mashup of increase/decrease available & reserved quantity, already far better covered individually by clusters A and B - adds no new lesson. |

## Totals

68 archived tests: **13 dropped outright** (cluster A:
`get_available_quantity_9`, `increase_3`, `increase_4`, `decrease_3`; this
pass: `test_action_done_1`, `test_update_quant_with_forbidden_field`,
`test_update_quant_with_forbidden_field_02`, `test_to_date_consignment`,
`test_quant_rounding`, the multi-company angle split off of
`test_relocate` (`test_relocate_wizard_restricts_destination_packages_by_company`),
`test_inventory_adjustment_package`, `test_set_on_hand_quantity_tracked_product`,
and `test_action_done_quants_cache_scope`
- all dropped after review: owner doesn't want the
duplicated-serial-relocation / clear-package-in-inventory-mode usecases
protected; the consignment test didn't actually exercise consignment
filtering at all, it only checked `qty_available` at a `to_date` before
the receipt happened; the rounding test queried `_get_reserve_quantity()`
with `packaging_uom_id` set to the product's own base UoM, not an actual
packaging, so it tested nothing specific; the multi-company relocate test
was too advanced a scenario for the wizard layer - that restriction
belongs as a basic constraint on `stock.move.line`/`stock.quant`
instead; the package-on-the-move-line test and the tracked-product
auto-apply test were both already covered by the basic quant/inventory
unit tests; the cache-scoping test's own behavior is already observable
through classic move/inventory usage, not worth spying on the internal
cache directly), **1 mostly-redundant** with only its new angle kept
(`test_mix_tracked_untracked_1`), the rest kept or merged across
**51 new tests** (13 cluster A + 4 cluster B + 34 this pass, net of
merges and the post-review cuts - including `test_quant_creation`/
`test_diff_unset_after_create` merged into one test on the owner's own
request, same receipt and quant, both assertions fit together), landing
in `test_inventory_adjustment.py` (most), `test_move.py` (removal
strategy + caching + `test_change_tracking_1`, caught on a post-pass
audit diffing every archived test name against everything documented),
`test_packing.py` (the least-packages removal-strategy cluster, moved
there from `test_move.py` on the owner's own call - it's inherently
package-centric), and `test_lot_serial.py` (1 test).

Full `/stock` tag: **247/247, 0 errors** (258/258 before any post-review
cuts), confirmed on a real DB after a bug-fixing round (history 39 has
the full story - mostly one recurring mistake, a
`_gather(..., strict=True)` call missing `lot_id=`/`package_id=` after
changing one, see SKILL.md point 24).

`archive/test_quant.py` deleted (`git rm`, preserving history) - task
`triage-quant` is done.
