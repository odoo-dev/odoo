---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 17: forecast availability + grouping of the remaining tests into groups A-H
tags: forecast_availability, forecast, groups A-H
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1626-1710; "User" = arm
---

- 17th cluster: **forecast availability** (`test_forecast_availability`,
  `test_inter_wh_and_forecast_availability` - 2 tests). The remaining
  `test_move.py` territory is ~24 leftover singletons spanning several
  unrelated themes rather than one cluster - read all 24 (plus the 6
  already-deferred ones) and proposed grouping them into 8 sub-clusters
  before writing any code: **A** forecast availability (2, this one),
  **B** user-picked destination location surviving system overrides (3,
  `test_SML_location_selection` + `test_receive_more_and_in_child_location`
  proposed merged, `test_skip_putaway_if_dest_loc_set_by_user` proposed
  split into its two unrelated halves - a putaway-skip half for
  `TestPutaway` and a location-hierarchy-availability half for
  `test_move_reservation.py`), **C** show_* computed fields (2, merge into
  1 - `test_compute_show_info` + `test_show_quant_create_lots_only`), **D**
  lot/serial editing on `stock.move.lot_ids` (7 - `test_move_sn_warning`,
  `test_serial_tracking`, `test_internal_transfer_with_tracked_product`,
  `test_edit_serial_number_from_move`,
  `test_autocomplete_sml_location_based_on_sm_lot_ids`,
  `test_tracked_move_quantity_lot_ids_combined_write`,
  `test_modifying_lots_id_in_outgoing_picking` - several flagged as likely
  duplicates of each other or of already-ported tests, needs the closest
  look of any group; would be first real content for the still-empty
  `test_lot_serial.py`), **E** picking-level misc (5, →
  `test_transfer_flow.py` - `test_scheduled_date_after_backorder`,
  `test_recompute_stock_reference` (candidate drop),
  `test_internal_picking_uses_shipping_policy_from_picking_type`
  (candidate drop/fold), `test_picking_deadline_excludes_cancelled_move`,
  `test_move_state_after_split`), **F** likely duplicates of existing
  coverage (2, candidate drops pending direct comparison -
  `test_storage_category_restriction` vs
  `test_putaway_storage_category_quantity_capacity_blocks_once_full`;
  `test_correct_quantity_autofilled` vs
  `test_create_line_from_quant_in_different_uom`), **G** `free_reservation`
  tie-break (1, keep - distinct mechanic, nothing else covers it), **H**
  multicompany orderpoint (1, defer - real replenishment/orderpoint scope,
  no existing cluster touches that yet). User: "Go for A".
  Both of A's tests kept 1:1, renamed descriptively, no drops/merges.
  `common.py` has no `productA`/`uom_dozen` fixtures (old-common.py-only -
  see "Current state" history) - substituted `self.product`/
  `self.uom_pack_6`, adjusting the archive's expected numbers accordingly
  (the UoM factor changed from 12 to 6). Appended as a new `# ---- Forecast
  availability ----` section in `TestMoveReservation`, right after
  "Availability / reservation (cont'd)" and before "Initial demand" -
  thematically a direct continuation of availability/reservation
  mechanics, not its own far-off cluster (same placement reasoning as the
  initial-demand cluster earlier):
  - `test_move_quantity_in_move_uom_forecast_in_product_uom`: a move's
    `quantity` is expressed in its own UoM (pack of 6), while
    `forecast_availability` stays in the product's base UoM.
  - `test_forecast_availability_with_no_stock_between_warehouses`: a move
    with no stock anywhere reports the real shortfall (`-1`) both before
    and after confirm.

  Two follow-up requests from User on these, same turn: "can you check
  the forecast on the product level also" (both tests), and for the
  second test, "use the interwarehouse location instead of doing a
  direct transfer". Added `self.assertEqual(self.product.virtual_available,
  ...)` to both - the product-level "Forecasted Quantity" field
  (`qty_available + incoming_qty - outgoing_qty`), confirmed via
  `_compute_quantities_dict()` that it only counts a move once it's past
  `draft` (`state in ('waiting', 'confirmed', 'assigned',
  'partially_available')`), so the assertion goes after
  `_action_confirm()`, not before. For the second test, the archived
  version's own setup (`self._create_warehouse()` + a move straight to
  `other_warehouse.lot_stock_id`) isn't how Odoo actually routes between
  warehouses - a real resupply goes through `company.internal_transit_location_id`
  (`'Inter-warehouse transit'`, auto-created per company via
  `_create_per_company_locations()`, inactive by default) as an
  intermediate leg, not a direct warehouse-to-warehouse hop. Rewrote to
  move to that transit location instead - this also turned out to drop
  the need for a second warehouse entirely: `product._get_domain_locations()`
  with no context scopes "in warehouse" to `self.warehouse.view_location_id`'s
  descendants, and the transit location sits outside that (not a child of
  any warehouse's view location), so the move already reads as "outgoing"
  for `virtual_available` purposes without a second warehouse to make it
  so - confirmed empirically, not assumed. One rights gap found via
  real-DB run: activating the transit location
  (`transit_location.active = True`) needs `with_user(self.user_stock_manager)`
  - the class's default `stock_user` can't write `stock.location`.
  `test_move_reservation.py` now 1,302 lines, 63 tests total
  (`TestMoveReservation` 57 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, file tag: 57/57, full `/stock` tag: 120/120 passing, 0 errors.
  `test_move.py` triage progress still 148 of 170 (87%) - no test
  count/disposition change, just strengthened assertions on 2
  already-triaged tests.

