---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 15: move-line aggregation / delivery slip
tags: _get_aggregated_product_quantities, delivery slip, TestDeliverySlipReport, test_reporting, cancel
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1441-1558; "User" = arm
---

- 15th cluster: **move-line aggregation / delivery slip** (`_get_aggregated_product_quantities()`,
  the delivery-slip-printing grouping method - 7 tests, split across two
  spots in the archive: `test_move_line_aggregated_product_quantities*`
  early, `test_delivery_slip_*` much later, both about the exact same
  method). Read all 7 in full before proposing anything, plus 2 more
  interspersed in the same territory that turned out to be about
  something else entirely: `test_newly_added_move_line_is_picked_if_move_is_picked`
  (picked-flag propagation onto a newly split-off move line - different
  topic, flagged as belonging in `test_move_reservation.py`'s
  edit-a-move-line territory instead, left deferred rather than bundled
  in here) and `test_scrap_unlink_behavior_on_discard_with_and_without_context`
  (already triaged/dropped in the scrap cluster, nothing to do).
  Flagged before writing any code: `test_move_line_aggregated_product_quantities`
  itself is a 185-line god-test (4 products, a 2-level backorder chain) -
  proposed splitting its real lessons into 2 focused tests rather than
  porting it whole. User: "You can add them in reporting. Try to merge
  the cancel move in another test. also the splitted move and move_line
  could be merged" - placement in `test_reporting.py` (not
  `test_transfer_flow.py`, which I'd also floated), fold
  `test_delivery_slip_aggregated_lines_with_canceled_move_and_packaging`'s
  lesson into another test rather than keeping it standalone, and merge
  `test_move_line_aggregated_product_quantities_duplicate_stock_move`
  (two moves, same product) with
  `test_delivery_slip_quantity_aggregation_across_move_lines` (one move
  over-received, splits into two lines) into one test.
  User's follow-up, same turn: "You can add a specific class by report" -
  gave this cluster its own class, `TestDeliverySlipReport(TestStockCommon)`,
  in `test_reporting.py` alongside the still-empty `TestReporting` (that
  one stays scoped to forecast/inventory-overview reports per its own
  docstring - delivery slip aggregation is a different report entirely).
  Final 6 tests:
  - `test_aggregated_quantities_group_multiple_products_with_descriptions`
    (from the mega-test's first half): the same product with two
    different line descriptions becomes two separate aggregate entries,
    not one. User's follow-up review: "don't check the behavior of same
    product but with and without description" - the original port only
    varied description across two *different* products; strengthened to
    include the same product twice, once with a custom description and
    once without, confirming they land in separate entries too. Real-DB
    finding while fixing the resulting failure: `stock.move.description_picking`
    is **not actually empty by default** - it auto-fills with the
    product's own display name (`_compute_description_picking()`,
    `stock_move.py` ~827-836) whenever no custom description was set; the
    aggregate's own key-building logic (`_get_aggregated_properties()`,
    `stock_move_line.py` ~918-929) strips that exact-product-name text
    back down to an empty description segment, which is what actually
    makes a "no description" move group correctly - a test filtering
    move lines by `description_picking` truthiness, or by its sibling
    `description_picking_manual`, is checking the wrong thing entirely
    (both are truthy for both lines); confirmed via a throwaway debug
    print rather than guessing further, then rewrote to build the
    expected keys directly from known fixture values instead of trying
    to filter move lines by description.
  - `test_aggregated_quantities_reflect_undelivered_quantities_via_backorder`
    (from the mega-test's backorder-chain half, trimmed to one level): a
    product only partially delivered still reports its full
    `qty_ordered` in the aggregate, the rest tracked via its backorder.
    Originally also carried the cancelled-move lesson folded in (per
    User's earlier "merge the cancel move in another test" instruction) -
    a product whose move gets cancelled outright, in the same picking,
    still showing up in the aggregate with `quantity=False`. On review,
    User: "you can remove the cancel part since it's not possible
    anymore" - dropped that half entirely (not re-homed elsewhere); the
    test and its name shrank back down to just the backorder half, and
    the class docstring's "and cancellations" mention was removed to
    match (no cancellation test survives in this class).
  - `test_aggregated_quantities_sum_across_duplicate_moves_and_split_lines`
    (the requested merge): two separate moves for the same product
    (`_duplicate_stock_move`'s lesson) plus one of them over-received into
    a second line (`_across_move_lines`'s lesson), all collapsing into one
    aggregate entry. Two real-DB findings while writing this one:
    (1) a plain `action_confirm()` silently merges two such similar moves
    into one (same lesson as the chained-move cluster's process point 13,
    re-encountered) - fixed with `_action_confirm(merge=False)`; (2) first
    tried this as a delivery (drawing from real stock) and over-delivering
    one move's `quantity` just grew its one existing line in place instead
    of splitting a second one - traced to `_set_quantity_done_prepare_vals`
    (`stock_move.py` ~2585-2664): it first tries to grow the existing line
    by reserving more from the *same* quant at the line's own location,
    and only creates a genuinely new line if that's not possible; a
    receipt bypasses reservation entirely (nothing to grow into at a
    virtual supplier location), so there it always falls through to
    creating a new line. Rewrote as a receipt (matching what the archive's
    own `_across_move_lines` used, for exactly this reason, now
    understood rather than just copied).
  - `test_aggregated_quantities_scoped_to_one_package` (`_two_packages`,
    kept 1:1): `strict=True` scopes the aggregate to one specific package
    at a time.
  - `test_aggregated_quantities_modes_for_partially_packed_order`
    (`_incomplete_package`, kept 1:1): default / `strict=True` /
    `except_package=True` read a partially-packed order three different
    ways.
  - `test_aggregated_quantities_convert_to_packaging_uom`
    (`_with_pack_uom`, kept 1:1): plain-unit lines across two packages
    aggregate correctly converted into the move's packaging UoM.
  `test_reporting.py` now 192 lines, `TestDeliverySlipReport` 6 tests
  (`TestReporting` stays empty, no test for it yet). Real DB run:
  `TestDeliverySlipReport` alone 6/6, full `/stock` tag: 114/114 passing,
  0 errors. Combined across the six active bucket files
  (`test_move_reservation.py`/`test_warehouse_routing.py`/
  `test_transfer_flow.py`/`test_scrap.py`/`test_packaging.py`/
  `test_reporting.py`): **100/100 passing, 0 errors, ~11,896 queries**
  (runtime fluctuates with machine load this run, ~13-34s observed - query
  count is the stable figure). `test_move.py` triage progress now 140 of
  170 (82%).

16. **Keep test docstrings simple - don't add context or explain specific
   behavior in them, unless it genuinely earns its place.** User: "Keep
   the comments of test simple and don't add context or specific behavior
   in it. Except if it makes really sens[e]." Several recent clusters'
   docstrings had grown into multi-sentence explanations of *why* a
   mechanism works, reasons for a design choice, or cross-references to
   other tests - more suited to this skill's own history log than to the
   test file itself. Going forward: a one-line statement of what the test
   shows, no more, unless the test is a genuine regression guard for a
   specific historical bug (e.g. the UoM-rounding test below) where the
   "why" really is load-bearing context a future reader needs.

