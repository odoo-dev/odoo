---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 16: UoM conversion (test_move_compute_uom)
tags: uom, uom_pack_6, rounding, conversion
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1559-1625; "User" = arm
---

- 16th cluster: **UoM conversion** (`test_move_compute_uom`,
  `test_change_move_line_uom`, `test_decrease_move_quantity_with_move_line_in_different_uom`,
  `test_move_line_qty_with_quant_in_different_uom`,
  `test_set_quantity_done_with_rounding_issues` - 5 tests, named by
  "UoM" explicitly in the archive). Read all 5 in full, plus one more
  interspersed in the same territory that turned out unrelated:
  `test_move_line_compute_locations` (a move line's `location_id`/
  `location_dest_id` defaulting from the move or the picking - different
  topic, flagged and left deferred, the 6th open/deferred test).
  Proposed before writing any code: fold `test_move_compute_uom` (a
  move's `uom_id` follows a product change) into the existing
  `test_new_move_demand_defaults_to_zero_and_survives_product_change`
  (which already changes `product_id` on a bare move) rather than a
  near-duplicate standalone test; keep the other 4 as-is, each a
  genuinely distinct mechanic. User, same turn: see process point 16
  above (docstring brevity) - applied to all 5 new/folded tests here.
  Switched the archive's `uom_dozen` (factor 12) to this refactor's
  standard `uom_pack_6` (factor 6) throughout, picking numbers that land
  on a clean value (same discipline as the scrap cluster's rounding
  lesson - no `x/6`-boundary ambiguity).
  - Folded into `test_new_move_demand_defaults_to_zero_and_survives_product_change`:
    switching to a product with a genuinely different UoM (kg, not just
    `product_serial` which happens to share the default unit UoM) proves
    the recompute actually happened, not just coincidentally unchanged.
  - `test_edit_reserved_line_uom_recomputes_quant_reservation`: editing
    a reserved line's UoM (with and without also changing quantity)
    recomputes the quant's `reserved_quantity`.
  - `test_decrease_move_quantity_with_line_in_different_uom`: shrinking
    `move.quantity` keeps a line in a different UoM in sync.
  - `test_create_line_from_quant_in_different_uom`: creating a line via
    `quant_id` on a move in a coarser UoM reserves correctly.
  - `test_forcing_exact_quantity_keeps_rounding_remainder_valid`: an
    imperial-UoM (oz/gram) rounding discrepancy, forced to the exact
    demand, creates a near-zero remainder line without corrupting
    reserved quantity - a real regression guard, kept closer to the
    archive's own numbers/wording than the others per process point 16's
    exception.
  New `# ---- UoM conversion ----` section in `TestMoveReservation`,
  right after "In-date / removal strategy".
  **Unrelated flaky test found and fixed along the way**: a full-suite
  run surfaced `test_edit_done_move_line_follows_lot_change_keeps_in_dates_correct`
  (from the in-date cluster) failing intermittently - reran it 3x in
  isolation, failed once. Root cause: its `initial_in_date_lot2` is
  captured live (`fields.Datetime.now()` at receipt time, no backdating,
  unlike `lot1`'s deliberately-backdated value), and something in the
  lot-reassignment path re-stamps it close to but not exactly equal to
  that original capture when the two happen to cross a second boundary -
  exactly why the *archive's own* in-date tests always used
  `assertAlmostEqual(..., delta=timedelta(seconds=1))` instead of exact
  equality for a live-captured `in_date`, a precedent I'd deviated from
  without registering why. Fixed both occurrences of this pattern in the
  in-date cluster's tests (`test_edit_done_move_line_follows_lot_change_keeps_in_dates_correct`
  and `test_adding_a_move_line_to_a_done_move_carries_its_in_date`) to
  use the tolerant comparison for the live-captured value; the
  deliberately-backdated `lot1` comparison stays an exact `assertEqual`,
  it's a fixed value under the test's own control. Reran 2x after the
  fix, 0 failures. **Lesson**: when `in_date`/similar is compared without
  an explicit tolerance in a ported test, check whether the archive's own
  version used `assertAlmostEqual` for a reason before dropping it to
  `assertEqual`.
  `test_move_reservation.py` now 1,270 lines, 61 tests (57 + 4,
  `TestMoveReservation` 55 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, full `/stock` tag: 118/118 passing, 0 errors (twice, to confirm
  the flake fix held). Combined across the six active bucket files:
  **104/104 passing, 0 errors, ~12,185 queries, ~13.3s**. `test_move.py`
  triage progress now 146 of 170 (86%).

