# `archive/test_batch_picking.py` + `archive/test_wave_picking.py` + `archive/test_auto_waving.py` — triage log

Test-by-test record of what was decided for the three batch and wave archived files
(1340 + 632 + 424 lines, 25 + 15 + 5 = 45 test methods). Everything landed in
`test_batch_wave.py` (`TestBatchWave`, `TestBatchWaveAuto`).

Triaged solo, then reviewed with the owner (amahm). The three archived files are deleted.
The flow no test covers and the bugs found along the way are listed in task
`triage-batch-wave`.

Legend: **kept** (ported, usually renamed/simplified) · **merged** (folded into another
kept test) · **dropped** (not ported).

## Cluster: manual creation (both wizards)

| Original name | Status | New name | Why |
|---|---|---|---|
| wave `test_creation_from_pickings` | **kept (renamed)** | `test_add_pickings_to_a_new_or_existing_batch` | `stock.picking.to.batch` wizard, never covered by the batch file (it used raw `create()`). Asserts through `pickings.batch_id` via `_add_pickings_to_batch`, not the notification URL. The action lookup (`res_model`, archive:176) is not ported, the helper creates the wizard directly. Also asserts the "Draft" option of the wizard, not in the archive. |
| wave `test_add_to_existing_wave_from_pickings` | **merged** | into the test above | Its `mode='existing'` half (on a plain batch, the wave added nothing). The notification title (archive:228) is not asserted, the helper reads `pickings.batch_id`. |
| wave `test_creation_from_lines` | **kept (renamed)** | `test_add_lines_to_a_new_or_existing_wave` | Core wave creation: whole transfer joins without a split, responsible set. The action lookup (`res_model`, archive:158) is not ported, the helper creates the wizard directly. Also asserts the new wave is in progress, not in the archive. |
| wave `test_add_to_existing_wave_from_lines` | **merged** | into the test above | Its `mode='existing'` half. |
| wave `test_operation_type_in_wave` | **merged** | into the test above | Only `wave.picking_type_id == the lines' type` mattered, the 3-step reception was setup noise. |
| wave `test_wave_trigger_errors` | **dropped, replaced** | `test_batch_rejects_incompatible_pickings` | Part 1 (no `active_model` context) is not reachable. Part 2 (lines of 2 companies) is not reachable either: `picking.company_id` is related to its operation type, so 2 companies always means 2 types and `default_get` rejects them first. Replaced by the reachable rejection: mixed operation types, in both wizards. Also a confirmed batch refusing a done picking and a draft picking, not in the archive. |

## Cluster: batch lifecycle and fields

| Original name | Status | New name | Why |
|---|---|---|---|
| batch `test_batch_scheduled_date` | **kept (renamed)** | `test_batch_scheduled_date_is_the_earliest_picking_date`, `test_emptying_or_cancelling_a_batch` | Earliest-date compute when a transfer is added, removed or rescheduled while in the batch (archive:116-119). Transfers keep their own dates. The emptied batch has no date (archive:148), in `test_emptying_or_cancelling_a_batch`. The commented-out onchange part is not ported: `Form` holds many2many values as ids only and sends no subfields for them (`odoo/tests/form.py:623-627`, `:1008-1009`), so the transfer dates the onchange writes are never saved. |
| batch `test_remove_all_transfers_from_confirmed_batch` | **merged** | `test_emptying_or_cancelling_a_batch` | Removes the transfers one by one through the batch form (`Form`) instead of `write([5])`. The batch stays in progress until the last one goes, then is cancelled, next to a batch cancelled with `action_cancel` in the same test. Beyond the archive: moving the last picking of a confirmed batch with the "Add to batch" wizard cancels the batch it left (`stock_picking.py:717`). |
| *(none - new)* | **kept** | `test_batch_is_done_or_cancelled_with_its_pickings` | Not ported from any archived test. A batch follows its pickings handled one by one: done once the last one is validated, cancelled once all are cancelled. The archive only reached `done` through batch validation and `cancel` by emptying the batch. |
| batch `test_batch_validation_without_backorder` (responsible part) | **kept (split out)** | `test_batch_responsible_propagates_to_its_pickings` | Set and remove propagate to every transfer. Also shows joining a batch without a responsible clears the transfers' own (`assign_batch_user(False)` on join). |
| batch `test_batch_merge` | **kept (renamed)** | `test_merge_batches` | Same coverage (fewer than 2, states differ, earliest batch's description and date, a batch without date, guard of 31458cb05a71). Batches built through the wizard, the draft one with `is_create_draft`. |
| batch `test_stock_picking_batch_sm_to_sml_synchronization` | **kept (renamed)** | `test_batch_transfer_quantity_and_details_stay_in_sync` | A `Form` test instead of the browser tour: the transfer opened from the batch (`stock_picking_view_form_from_batch`) and the move's Details (`action_show_details`), as `test_move.py:1072`. The batch form JS the tour was written for (319e20a3269b) was reverted in 3ccb87408b66, the sync left to check is server side. |

## Cluster: batch validation and backorders

| Original name | Status | New name | Why |
|---|---|---|---|
| batch `test_simple_batch_with_manual_quantity` | **merged** | `test_validate_a_batch_with_nothing_picked` | Both transfers done, done batch can't be deleted. The batch Check Availability button is `test_backorder_lines_form_a_new_wave`. Not ported: "not assigned despite stock" (manual reservation artifact) and the quant asserts (implied by the done moves). An empty batch can't be confirmed, not in the archive. The draft-batch/draft-picking confirm angle (archive:158-160, the setUp's draft batch) was ported as its own test, `test_batch_form_confirms_its_draft_pickings`, then dropped on review (arm, 2026-12-04): no extra value over the other batch tests. |
| batch `test_simple_batch_with_wizard` | **merged** | `test_validate_a_batch_with_nothing_picked`, `test_validate_a_batch_with_nothing_picked_and_backorder_declined` | Same outcome with nothing picked. Originally one test covering both the keep- and decline-backorder branches via `subTest(cancel_backorder)`; split into two distinct tests on review (arm, 2026-12-04) - a `subTest` loop hides which branch actually failed, and the two branches are different enough lessons to deserve their own names. `test_validate_a_batch_with_some_picked` covers the picked branch separately. Quant asserts not ported (implied by the done moves). |
| batch `test_batch_with_backorder_wizard` | **merged** | `test_validate_a_batch_with_nothing_picked` | Only the partly reserved transfer gets a backorder. No manual quantities: reservation already gives them. The wizard's `pick_ids` count (archive:237) and the quant asserts are not ported. |
| batch `test_batch_with_immediate_transfer_and_backorder_wizard` | **merged** | `test_validate_a_batch_with_nothing_picked` | Nothing picked with one partly reserved transfer, the same path as `test_batch_with_backorder_wizard`. The wizard's `pick_ids` count and the quant asserts are not ported. |
| batch `test_backorder_on_one_picking` | **merged** | `test_validate_a_batch_with_nothing_picked_and_backorder_declined` | Both done, both stay in the batch, a declined backorder leaves no backorder - this is specifically the decline-backorder branch, now its own test (see the split above). The quantity 5 comes from reservation (15 in stock) instead of typed. The demand kept at 10 after declining (archive:710) is asserted for a single picking at `test_transfer_flow.py:98`. |
| batch `test_batch_with_immediate_transfer_and_backorder_wizard_with_manual_operations` | **merged** | `test_validate_a_batch_with_some_picked` | Main `pickings_to_detach` test: the unpicked transfer leaves the batch, still `assigned`. The wizard's `pick_ids` count (archive:367) is not ported. |
| batch `test_batch_validation_without_backorder` (detach part) | **merged** | `test_validate_a_batch_with_some_picked` | No picking leaves the batch before the backorder question is answered (archive:959-960), guard of 2888c88d7cf7 (opw-4320352, discarding the wizard detached the unpicked picking). |
| batch `test_batch_with_backorder_wizard_partially_done` | **merged** | `test_validate_a_batch_with_some_picked`, `test_backorder_of_a_validated_batch_goes_to_another_batch` | Manual batch instead of auto batch, quantities set to 4 and 0 instead of unlinking move lines. The empty delivery goes back to `confirmed`. The empty receipt that stays `assigned` (the other `action_done` branch) is the receipts batch of that test. Its docstring claimed the backorder is not linked to the batch being validated, which nothing asserted: that is `test_backorder_of_a_validated_batch_goes_to_another_batch`. The wizard's `pick_ids` count is not ported. |
| wave `test_validatation_of_partially_empty_picking` | **merged** | `test_validate_a_batch_with_some_picked` | Receipts batch with one receipt at 0, everything picked: the receipt stays `assigned`, leaves the batch, loses `picked`. Guard of ddd28c510689 (opw-3884043), the `assigned` and empty branch of `action_done`. |
| wave `test_validate_wave_with_zero_qty_picking` | **merged** | `test_validate_a_batch_with_nothing_picked`, `test_validate_a_batch_with_some_picked` | Plain batch despite its name. The `confirmed` with no quantity detach branch (`stock_picking_batch.py:260`) is covered by a delivery never reserved and by a delivery set to 0, back to waiting for stock. |
| batch `test_backorder_batching_2` | **merged** | `test_validate_a_batch_with_nothing_picked` | Re-batching a backorder is plain batching. The validated pickings stay in the done batch and the backorder keeps the rest. Not ported: the moves `picked` after validating with nothing picked (archive:1116-1119). |

## Cluster: wave splitting

| Original name | Status | New name | Why |
|---|---|---|---|
| wave `test_wave_split_picking` | **merged** | `test_wave_takes_only_the_selected_move_lines` | Whole move relinked to a new transfer in the wave, original keeps its other move. The `scheduled_date` check (explicit in `copy_data`) is kept, set at creation instead of writing every picking of the DB. |
| wave `test_wave_split_move` | **merged** | `test_wave_takes_only_the_selected_move_lines` | `move._split()`: a move with only some lines selected is split, on a 1-pack-of-6 move reserved as 4 + 2 units. The archive's serial numbers are not ported: tracking adds nothing to the split. |
| wave `test_wave_split_move_uom` | **merged** | `test_wave_takes_only_the_selected_move_lines` | `self.uom_pack_6` instead of the inactive dozen: taking the 2-unit move line of a 6-unit move leaves 0.67 pack on the original move, and the new move falls back to units (`stock_move.py:2506`). Asserts the new move's UoM, which the archive didn't. |
| wave `test_wave_mutliple_move_lines` | **kept (renamed)** | `test_wave_takes_part_of_a_move_added_by_hand` | Move lines added by hand make a move with no demand, splitting one into a wave leaves the original demand at 0 (`stock_move.py:2519`, clamp from 4da8c6ebca02). The scenario d6ecbf36a027 added after an immediate transfer traceback. |
| wave `test_add_partially_assigned_move_to_batch` | **merged** | `test_selecting_every_line_of_a_picking` | `lines == picking.move_line_ids` branch: whole transfer linked with its unreserved demand. Rebuilt on a real delivery short of stock (the archive's "internal" picking went from customer to stock). |
| wave `test_dont_add_empty_move_to_batch` | **merged** | `test_selecting_every_line_of_a_picking` | Setting the move quantity to 0 deletes its lines, so the branch hit is "a move without lines is not selected" (`stock_move_line.py:1425`), not the `is_zero` line check. Rebuilt as a delivery move with nothing reserved. |
| wave `test_not_assign_to_wave` | **kept (renamed, rebuilt)** | `test_new_move_never_joins_a_wave_picking` | The archived version proved nothing: its new move had no `reference_ids`, and `_search_picking_for_assignation()` returns no picking without one, so it always got a new transfer. Rebuilt with a shared `stock.reference`: a first added move joins the transfer (control), the second one gets its own once the transfer is waved. Confirmed as the test user, who has the batch group: the wave exclusion only applies then. The second move's own picking is asserted to exist (archive:443). |

## Cluster: put in pack

| Original name | Status | New name | Why |
|---|---|---|---|
| batch `test_put_in_pack` | **kept (renamed)** | `test_put_in_pack_across_the_batch_pickings` | One package over both transfers, checked line by line, guard of 58316d154642. Destination wizard when lines go to different destinations, package ends at the chosen one. The backorder wizard's `pick_ids` count (archive:406) is not ported. The archive's manual reservation asserts are gone, the batch Check Availability button is covered by `test_backorder_lines_form_a_new_wave`. |
| batch `test_put_in_pack_within_single_picking` | **kept (renamed)** | `test_put_in_pack_on_one_picking_of_a_batch` | Only that transfer's lines are packed. |
| batch `test_same_package_several_pickings` | **kept (renamed)** | `test_batch_estimates_shipping_weight_and_volume_from_packages_and_loose_lines` | Package type dimensions changed to 1000 x 1000 x 100 mm so the volume is exactly 0.1 m³. Each move done with its own quantity (3 and 7), the guard of 3036cad27ded (OPW-2976150). Renamed again on review (arm, 2026-12-04) to match this suite's naming convention (a descriptive clause, not a noun phrase). |

## Cluster: auto batch

| Original name | Status | New name | Why |
|---|---|---|---|
| batch `test_auto_batch` | **kept (renamed)** | `test_auto_batch_by_contact` | Main auto batch test, on `cls.picking_type_out` (the dedicated "Special Delivery" type only avoided demo data). Same contact → same batch, lone contact → own batch, batch responsible, validating one transfer alone takes it out. Beyond the archive: with Auto-confirm off, a new auto batch stays a draft, a later picking of the same contact joins it, and a batch in progress takes no new picking (`stock_picking.py:2038`). |
| batch `test_auto_batch_3` | **kept (renamed), split** | `test_picking_joins_a_batch_once_stock_arrives`, `test_picking_joins_a_batch_once_a_partial_quantity_is_set_by_hand` | A delivery only partly available (part of the stock arrives, or a quantity typed by hand) is auto batched - originally one test with `subTest(how)`, split into two distinct tests on review (arm, 2026-12-04): avoid `subTest`, prefer separate named tests. Guard of b295c5f0e0b8 (opw-5441718). |
| batch `test_process_picking_with_reception_report` | **kept (renamed, trimmed)** | `test_backorder_joins_the_auto_batch` | `auto_show_allocation_report` dropped: inert without `move_dest_ids`, it no longer reproduced the 2023 bug (838718cc7631). The partnerless delivery dropped too: both types are auto here, and type isolation is part of the domain, not this test's point. |
| batch `test_backorder_batching` | **merged** | into the test above | Same scenario (partial validate of one batched receipt, backorder joins). |
| batch `test_backorder_batching_3` | **kept (renamed)** | `test_unpicked_picking_is_auto_batched_again_after_batch_validation` | Through `batch.action_done()` + the backorder wizard, not the `skip_backorder` context (only the wizard sets it in the UI). One `picked = True` write: which transfers were worked on is the point of the test. |
| batch `test_backorder_batching_4` | **kept (renamed), un-merged** | `test_unpicked_picking_stays_unbatched_after_manual_batch_validation` | Same scenario with manual batching: the detached transfer stays unbatched. Originally merged into the test above as a `subTest(batch_creation_type='manual')` branch; split into its own test on review (arm, 2026-12-04): avoid `subTest`, prefer separate named tests. First landed in `TestBatchWaveAuto` (flipping `batch_creation_type` back to `'manual'` for just this one test), then moved to `TestBatchWave` on a second pass (arm, 2026-12-04): manual batching is that class's whole premise, no override needed there. |
| batch `test_auto_batch_02` | **kept (renamed, slimmed)** | `test_auto_batch_by_source_and_destination_location` | Real routing on `cls.warehouse` (three-step reception) instead of two `sudo()` warehouses + inter-warehouse resupply + orderpoints. Same behavior: chained transfers are batched by location as each step becomes ready (quality control by source, storage by destination). Source-location grouping moves from the WH1 delivery type to quality control. |

## Cluster: auto wave

| Original name | Status | New name | Why |
|---|---|---|---|
| auto `test_group_by_partner_and_location` | **kept (renamed, slimmed)** | `test_auto_wave_by_contact_and_location` | One wave per contact with only the Shelf 2 lines, on 3 deliveries for 2 contacts instead of the 5-delivery fixture. Keeps the only check that a wave option stops plain auto batches: the delivery left with the Shelf 1 line has no batch. Both waves' names asserted (archive:213). Beyond the archive: a delivery reserved later for the same contact and location joins the open wave (`stock_move_line.py:1590-1630`). |
| auto `test_group_by_locations` | **kept (renamed, fixed, slimmed)** | `test_auto_wave_by_nearest_parent_location` | Archive bug fixed: archive:267 re-checked `wave_1`, so the Stock wave's line locations were never checked. The port uses one delivery with one line per location (Stock, Shelf, Shelf Bin, outside Stock): the Shelf and Bin lines share a wave, the Stock line has its own, the outside line has none. A second delivery for another contact joins the Shelf wave, so one location wave holds several contacts' pickings (archive:259, 266), and the Stock wave's name is asserted (archive:262). |
| auto `test_group_by_country_and_product` | **kept (renamed, trimmed)** | `test_auto_wave_by_country_and_product` | One wave per (country, product), with the wave name. Zero-quantity part dropped: `test_backorder_lines_form_a_new_wave` sets a line to 0 and asserts it lands in the new wave, same path as ab183a6cf884. |
| auto `test_group_only_when_auto_batch_is_enable` | **merged** | into the test above | First step: same options with manual creation, a confirmed delivery stays out of any wave. Same `self.product` as the auto step, new deliveries instead of re-assigning the same ones, no extra 99-unit quants. |
| auto `test_auto_wave_skip_current_batch` | **kept (renamed, simplified)** | `test_backorder_lines_form_a_new_wave` | Regression (merging into the wave being validated raised a `UserError`). Two one-move deliveries of `self.product` instead of the 5-delivery fixture: the waved pickings are linked whole instead of split, the wave validation and backorder path stay the same. New wave found through the backorder's line, not a search on `is_wave`. |

## Cluster: naming

| Original name | Status | New name | Why |
|---|---|---|---|
| batch `test_batch_name_with_complex_prefix` | **kept (renamed)** | `test_batch_name_from_sequence_prefix` | Prefix with several "/" keeps everything before the number, type prefix inserted before it. |
| batch `test_batch_name_with_wrong_separator_prefix` | **merged** | into the test above | Prefix without "/": name still built, type prefix in front, chatter warning. |

## Totals

Of the 45 archived tests: **21 kept**, **23 merged**, **1 dropped** (`test_wave_trigger_errors`, replaced by
`test_batch_rejects_incompatible_pickings`). 0 left open. (21 + 23 + 1 = 45.)
`test_batch_validation_without_backorder` counts as kept: its responsible part is kept, its detach part merged.

Net change to the suite: **30 new test methods** in `test_batch_wave.py` (`TestBatchWave` 20, `TestBatchWaveAuto` 10),
fed from an empty scaffold. One of them has no archived origin:
`test_batch_is_done_or_cancelled_with_its_pickings`.
Verified on a fresh DB: the 2 classes **30/30 passing, 0 errors**, full `/stock` tag **228/228**.
