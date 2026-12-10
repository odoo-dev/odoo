# `archive/test_immediate.py` + `archive/test_picking_tours.py` — triage log

Test-by-test record of what was decided for these two archived files (63 + 143
lines, 2 + 4 test methods). Triaged solo (owner asked to "start the full
cluster" without per-cluster check-ins - same spirit as decision
`solo-full-file-triage`), across three different new files by topic rather
than the single file the task's `touches:` originally guessed - see "Placement"
below.

## `archive/test_immediate.py` (`StockMove(TransactionCase)`, 2 tests)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_show_detailed` | **merged** | into `test_show_quant_and_lot_fields_depend_on_picking_type_lot_settings` (`test_move.py`) | That existing test already covers `show_quant`'s incoming/outgoing and lot-tracking branches; this archived test's one genuinely distinct angle - a non-storable (consumable) product never shows the quant widget, even outgoing - was the only part not yet covered, added as one more `assertRecordValues` case rather than a whole new test. |
| `test_create_move_line_reserved` | **kept (renamed, rewritten)** | `test_adding_a_move_line_to_a_draft_move_marks_it_assigned` (`test_move.py`) | Genuinely distinct, not covered elsewhere: manually creating a `stock.move.line` directly on a still-*draft* move (no `action_confirm`/`action_assign` ever called - the "detailed operations"/immediate-transfer UI flow) computes the move's own `state` straight to `assigned`, `picked` staying `False`. The closest existing test (`test_add_move_line_to_done_move_updates_quant`) is about an already-*done* move instead - different mechanic. First draft left the move's own demand at 2 while the added line only covered 1, landing on `partially_available` instead of `assigned` - the archive's own `Form`-based version narrowed the demand to exactly 1 right before creating the line, which this rewrite had dropped; fixed by starting the move at `product_uom_qty=1` to match. |

## `archive/test_picking_tours.py` (`TestStockPickingTour(HttpCase)`, 4 tests)

Genuine browser tours (`self.start_tour(...)`), not portable to plain ORM
tests - checked `static/tests/tours/stock_picking_tour.js` first: all four
tour names (`test_generate_serial_1`, `test_generate_serial_2`,
`test_inventory_adjustment_apply_all`, `test_add_new_line_in_detailled_op`)
are still registered there, so the JS side is still live and these are worth
porting as real tour-wrapper tests, not dropping.

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_generate_serial_1` | **kept (renamed)** | `test_generating_serial_numbers_in_the_detailed_operations_modal` (`test_lot_serial.py`, new `TestLotSerialTour`) | Lot/serial generation is `test_lot_serial.py`'s whole scope - placed there by model, not by the task's original file guess (SKILL.md point 23). |
| `test_generate_serial_2` | **kept (renamed)** | `test_generating_lot_numbers_in_the_detailed_operations_modal` (`test_lot_serial.py`, same new class) | Same reasoning. |
| `test_inventory_adjustment_apply_all` | **kept (renamed)** | `test_apply_all_works_right_after_typing_the_last_entrys_quantity` (`test_inventory_adjustment.py`, new `TestInventoryAdjustmentTour`) | The inventory-count view's "Apply All" button is squarely `test_inventory_adjustment.py`'s territory, not transfer flow. |
| `test_add_new_line_in_detailled_op` | **kept (renamed)** | `test_new_detailed_operation_line_respects_unsaved_quantity_changes` (`test_transfer_flow.py`, new `TestTransferFlowTour`) | A delivery's detailed-operations popup is genuinely `stock.picking`/transfer-flow territory - this one stayed where the task file originally pointed. |

## Placement (owner's own request: "start the full cluster")

None of the 4 tour tests ended up in one single file - each landed by model/
feature area (SKILL.md point 23), in a **new `HttpCase`-based class** inside
the relevant topical file rather than inside that file's existing
`TestStockCommon`-based class(es): a browser tour is a fundamentally different
kind of test (needs a real running page, not just the ORM), so mixing it into
a `TransactionCase`-flavoured class would blur what each class actually needs
to run. This is the first tour test ported in this refactor - no earlier
precedent existed to follow, so this convention (one dedicated
`@tagged('-at_install', 'post_install') class Test<File>Tour(HttpCase)` per
file that needs one) is this session's own call; flag if a different shape is
wanted before more tour tests land elsewhere (`triage-report-tours-overview`
will need the same choice).

Verification: this sandbox has no browser (chrome/chromium) installed, so the
tour's own `start_tour()` step self-skips (`websocket-client module is not
installed` / chrome-not-found path in `odoo/tests/common.py`) rather than
actually driving a page - confirmed each test's own Python `setUp`/test body
still runs cleanly up to that point (product/lot/picking creation, no
tracebacks) before the skip, which is the most this sandbox can verify. The
tours themselves are untouched JS, already exercised elsewhere (CI/other
machines with a browser) - not re-verified here.

## Totals

6 archived tests: 1 merged, 5 kept (renamed, one of those also rewritten),
0 dropped. `archive/test_immediate.py` and `archive/test_picking_tours.py`
both deleted (`git rm`).

Full `/stock` tag: pending final confirmation (expect 283 = 279 + 4 new tests;
the merge doesn't add a test, the renamed/rewritten one doesn't either).
