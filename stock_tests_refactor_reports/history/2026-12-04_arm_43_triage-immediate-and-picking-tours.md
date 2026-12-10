---
who: arm
when: 2026-12-04
scope: task triage-immediate-and-picking-tours, archive/test_immediate.py + archive/test_picking_tours.py - solo full-file pass
tags: show_quant, HttpCase, start_tour, tour, TestLotSerialTour, TestInventoryAdjustmentTour, TestTransferFlowTour, websocket-client
source: this session
---

Claimed and triaged solo in one pass (owner: "You can already start the full
cluster" - same spirit as decision `solo-full-file-triage`, just for a much
smaller file pair this time: 2 + 4 tests, 206 lines total). Full detail,
test-by-test: `test_immediate.md`.

## `test_immediate.py`'s 2 tests

Both are really `stock.move`/`stock.move.line` mechanics (bucket 2), not
transfer-flow (bucket 1, what the task's own `touches:` had originally
guessed) - placement corrected per SKILL.md point 23, landed in `test_move.py`
instead.

- `test_show_detailed` (storable vs. consumable product, `show_quant`) turned
  out to be almost entirely redundant with the already-existing
  `test_show_quant_and_lot_fields_depend_on_picking_type_lot_settings` - that
  test already varies picking direction and lot-tracking, just never a
  non-storable product. Folded in as one more `assertRecordValues` case
  instead of a whole new test.
- `test_create_move_line_reserved` (manually creating a move line on a
  still-*draft* move computes `state='assigned'`, `picked=False`) had no
  existing equivalent - the closest hit,
  `test_add_move_line_to_done_move_updates_quant`, is about an already-*done*
  move, a different mechanic entirely. Ported as
  `test_adding_a_move_line_to_a_draft_move_marks_it_assigned`.

First draft of the second one failed for real on a Postgres DB:
`AssertionError: 'partially_available' != 'assigned'`. The rewrite had
simplified away a step the archive's own `Form`-based version did on purpose
- narrowing the move's `product_uom_qty` down to exactly 1 (matching the
one unit the hand-created move line would cover) right before creating that
line, so the move ends up *fully* covered. The simplified version left
demand at 2 while the line only covered 1, landing on the equally-real but
different `partially_available` instead. Fixed by starting the move at
`product_uom_qty=1` to match - a small but genuine reminder that "clean
rewrite" (SKILL.md point 6) still has to preserve every condition the
original setup was actually testing, not just the parts that look load-
bearing on a read-through.

## `test_picking_tours.py`'s 4 tests: real browser tours, not droppable

All four are genuine `HttpCase`/`self.start_tour(...)` wrappers around real
JS tours. Checked `static/tests/tours/stock_picking_tour.js` first (SKILL.md
point 3's spirit, extended to tours): all four tour names
(`test_generate_serial_1`, `test_generate_serial_2`,
`test_inventory_adjustment_apply_all`, `test_add_new_line_in_detailled_op`)
are still registered there - the JS side is live, so these are worth porting
as real tour-wrapper tests, not dropping as dead weight.

None of the four ended up in one file. Each landed by model/feature area
(SKILL.md point 23), same as any other test, in a **new, dedicated
`HttpCase`-based class** inside the relevant topical file rather than mixed
into that file's existing `TestStockCommon`-based class:

- `test_generate_serial_1`/`_2` (lot/serial generation in the detailed-ops
  modal) → `test_lot_serial.py`, new `TestLotSerialTour`.
- `test_inventory_adjustment_apply_all` (the inventory-count view's "Apply
  All" button) → `test_inventory_adjustment.py`, new `TestInventoryAdjustmentTour`.
- `test_add_new_line_in_detailled_op` (a delivery's detailed-operations
  popup respecting unsaved quantity edits) → `test_transfer_flow.py`, new
  `TestTransferFlowTour` - the one that actually stayed where the task's
  `touches:` originally pointed.

This is the first tour test ported in this whole refactor - no earlier
precedent existed for how to organize one, so the "new dedicated `HttpCase`
class per file" shape is this session's own call, written up as its own
decision (`decisions/2026-12-04_arm_tour-tests-get-their-own-httpcase-class.md`)
since `triage-report-tours-overview` (bucket 8, still open) will need the
same choice later.

## Verification, given the constraints

This sandbox has no browser (no `chrome`/`chromium` binary) - confirmed
before assuming anything would just work. Each tour test's own
`start_tour()` call self-skips here (`websocket-client module is not
installed`, the path `odoo/tests/common.py` takes when it can't find a
browser) rather than erroring, which is itself useful signal: all four
tests' own Python `setUp`/test-body code (product/lot/picking creation, the
real pre-tour state) ran clean up to that skip point, with no traceback -
the most this sandbox can verify for a tour test. The tours' own JS/browser
behavior is exercised elsewhere (CI, a machine with a real browser), not
re-verified here.

## Wrap-up

`archive/test_immediate.py` and `archive/test_picking_tours.py` both deleted
(`git rm`). 6 archived tests: 1 merged, 5 kept (one of those also
meaningfully rewritten after the real-DB failure above), 0 dropped. Full
`/stock` tag: **284/284, 0 errors**.
