---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 20: lot/serial editing on stock.move.lot_ids (group D)
tags: lot_ids, serial, lot
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1815-1878; "User" = arm
---

- 20th cluster: **lot/serial editing on `stock.move.lot_ids`** (group D:
  `test_move_sn_warning`, `test_serial_tracking`,
  `test_internal_transfer_with_tracked_product`,
  `test_autocomplete_sml_location_based_on_sm_lot_ids`,
  `test_tracked_move_quantity_lot_ids_combined_write`,
  `test_edit_serial_number_from_move`,
  `test_modifying_lots_id_in_outgoing_picking` - 7 tests). First real
  content for `test_lot_serial.py` (bucket "Serial/Lot tracking", empty
  scaffold until now). Read all 7 in full before proposing anything -
  proposed: keep `test_move_sn_warning` (duplicate-serial warning dict at
  both move-line and move level, plus a location-auto-correct-on-
  lot_id-assignment check - nothing else covers any of this), keep
  `test_autocomplete_sml_location_based_on_sm_lot_ids` (per-serial
  location/package guessing when setting `move.lot_ids` - distinct), keep
  `test_tracked_move_quantity_lot_ids_combined_write` (a genuine,
  well-written phantom-delivery regression guard - not archive-numbered
  style, reads like a deliberate addition), drop `test_serial_tracking`
  and `test_internal_transfer_with_tracked_product` (both just "basic
  tracked transfer works", already shown by `test_receive_serial`/the
  mixed-tracking cluster), drop `test_edit_serial_number_from_move` (same
  lesson as the already-kept `test_edit_reservation_follows_lot_change`,
  just via `move.lot_ids` instead of `move_line.lot_id`) - flagged
  `test_modifying_lots_id_in_outgoing_picking` (zero-then-regrow
  autopopulation) as the one judgment call, since it covers a different
  angle than the combined-write test. User: "Go with the plan, merge the
  last one in."
  Final 3 tests, all in new `TestLotSerial(TestStockCommon)` content:
  - `test_duplicate_serial_number_warns_and_auto_corrects_location`
    (`test_move_sn_warning`, renamed): ported close to 1:1, using a
    locally-created `pack_location` (`self._create_location('Pack')`) in
    place of the archive's `self.pack_location` fixture (never existed in
    the new `common.py`).
  - `test_setting_move_lot_ids_guesses_each_lines_location_and_package`
    (`test_autocomplete_sml_location_based_on_sm_lot_ids`, renamed).
    Real-DB finding: first attempt used a second
    `self._create_location('Other')` for the "wrong location" serial -
    failed, because `_create_location` defaults its parent to
    `self.stock_location`, so that location was genuinely *inside* the
    move's own source hierarchy and got found normally, not falling back
    at all (the archive's own `pack_location` fixture was presumably
    *not* a child of stock - a separate top-level branch - which is why
    it triggered the fallback there). Fixed by using `self.scrap_location`
    instead (a different branch of the location tree entirely, already a
    `common.py` fixture) - genuinely unreachable from the move's source,
    correctly falls back to it.
  - `test_tracked_move_quantity_and_lot_ids_combined_write` (merges
    `test_tracked_move_quantity_lot_ids_combined_write` +
    `test_modifying_lots_id_in_outgoing_picking`, per User's "merge the
    last one in"): same 6-lot setup as the combined-write test; after the
    phantom-delivery guard zeroes everything, regrows to demand 2 with 2
    specific lots named explicitly (lines autopopulate to exactly those
    two - the `test_modifying_lots_id_in_outgoing_picking` angle), then
    grows once more to demand 3 with no `lot_ids` specified at all (a
    third line autopopulates from whatever's still available - didn't
    assert which specific lot, to avoid a fragile removal-order
    assumption, just the resulting count).
  7 archived → 3 new tests (3 dropped, 1 merge pair). `test_lot_serial.py`
  now 108 lines (first real content). Real DB run, file tag: 3/3 passing,
  0 errors.
  **Process change, same turn**: User: "Can you run the tests and the
  upgrade of md files and html in a background task since I don't need
  to check them and it slow the process" - see process point 17 above.
  Applied starting with this cluster's own verification runs.

