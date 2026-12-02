---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 9: edit a done move line (test_edit_done_move_line_1..14) + similarity pass over the new tests
tags: done move, edit quantity after validation, similarity, duplicates, rule category
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 884-963; "User" = arm
---

- 9th cluster: **edit a done move line** (`test_edit_done_move_line_1..14`,
  plus the 2 deferred from cluster 7, `test_mixed_tracking_reservation_3`/
  `_4` - 16 tests total). Proposed a merge/drop plan before writing any
  code, deliberately mirroring the naming/economy already established for
  the *reservation-time* equivalent cluster
  (`test_edit_reservation_follows_location_change`, `_lot_change`,
  `_combined_lot_and_package_change` - which never bothered with a
  package-alone or owner-alone test either). User confirmed the plan as
  proposed ("Go with the plan"). Final: 16 archived → 12 kept, 3 dropped
  (`_3` package-alone, `_4` owner-alone, `_12` redundant subset of `_14`), 1
  merge (`_5`+`_13` → `test_edit_done_move_line_follows_combined_lot_and_package_change`).
  Appended right after the "edit a reservation" sub-group (before
  `test_reservation_spans_tracked_and_untracked_quants`), since the two
  clusters are direct thematic counterparts.
  Real-DB finding (1 test failed on first run):
  `test_edit_done_move_line_10`'s own name/docstring claims zeroing a done
  *incoming* line's quantity "removes the quant" - it doesn't. The quant
  row persists at quantity 0; the archive's own `gather_relevant()` helper
  (`quants.filtered(lambda q: not (q.quantity == 0 and q.reserved_quantity == 0))`)
  filtered zero-rows out before display/assertion, masking this - a
  row-absence assertion via plain `_gather()` (no such filter) failed
  against a real DB. Fixed by asserting the available quantity directly (0,
  not negative) via `_check_inventory`, and renamed
  `test_edit_done_incoming_move_line_quantity_zeroed_undoes_quant` to drop
  the inaccurate "removes" claim - same lesson in spirit (undoing an
  incoming move's effect doesn't go negative, unlike an outgoing move's
  source restoring availability) without the wrong row-deletion claim.
  12 new tests total, all appended to `TestMoveReservation` (plain
  move-level, no picking needed) - 52 tests total now in
  `test_move_reservation.py`, 1,049 lines, 2 classes. Real DB run, both
  classes together: 52/52 passing, 0 errors, ~5,767 queries, ~6.85s.
  Combined with `test_warehouse_routing.py`'s `TestPutaway`: 65/65 passing,
  0 errors, ~7,137 queries, ~7.94s. Reports/dashboard updated to match
  (`test_move.md`'s new "edit a done move line" section has the full
  per-test table; the 2 deferred mixed-tracking tests are now resolved, no
  longer listed as open/deferred).
  On review, User: "test_edit_done_move_line_to_unavailable_location_goes_negative
  we already have a similar test no?" - yes: nearly byte-identical to
  `test_edit_reservation_to_unavailable_location_goes_negative` (the
  reservation-time equivalent, cluster 5), differing only in whether the
  move is validated before or after the location edit -
  `test_edit_done_move_line_follows_location_change` already proves the
  done-line mechanism mirrors the reservation-time one, so this added no
  new code path. Same reasoning as the `_3`/`_4`/`_12` drops above - dropped.
  11 tests in the cluster now, 51 total in `test_move_reservation.py`,
  1,054 lines. Real DB run: 51/51 passing, 0 errors, ~5,642 queries, ~6.21s.
- **Similarity pass** (User: "Can you do a pass on current test to find
  similarity"): re-read all 64 tests across `test_move_reservation.py` and
  `test_warehouse_routing.py` looking for the same class of issue as the
  one User just caught. Findings:
  - **Confirmed bug, fixed**: `test_putaway_rule_by_product_takes_precedence_over_category`
    and `test_putaway_rule_by_product_falls_back_to_category_when_product_does_not_match`
    both claim to use a "category-wide" rule but never set `category_id` -
    the exact same bug class already found once in this cluster (`_5`,
    fixed earlier). The first even named its unused variable
    `_rule_category` with no `category_id` set. Fixed both: create a real
    `product.category`, set `self.product.categ_id` to it, set
    `category_id` on the rule. Real-DB finding from the fix: with a
    genuine category match, the smart-button assertion folded into the
    precedence test (from the earlier smart-button-test drop) now needs to
    expect *both* rules, not just the product one - before the fix, the
    "category" rule was invisible to the smart button's domain (which
    checks `category_id`) for having no category at all, masking this.
    13 tests still in `TestPutaway` (no count change, substance fix only).
  - **Flagged as judgment calls, left for User to decide** (not acted on):
    `test_validating_move_line_steals_other_moves_reservation` vs
    `_lot_reservation` (same steal mechanism, lot variant's only addition
    is that the forced line must carry the matching lot); the lot-tracked
    equivalent of the just-dropped `_6`,
    `test_edit_done_move_line_lot_to_unavailable_lot_consumes_untracked_quant`
    (weaker case than the location one, since "falls back to untracked"
    is a different consequence than "goes negative" - locations have no
    untracked-pool analog); and
    `test_reservation_line_lot_reassigned_to_unavailable_lot_still_validates_clean`
    vs `test_edit_reservation_assigning_lot_afterwards_keeps_quantity`
    (both land clean on the untracked quant, differ in starting state).
  **Lesson for future passes**: when a rule/test variable is literally
  *named* after a characteristic (`_rule_category`, "category-wide" in a
  docstring) always check the actual `create()` dict sets that field -
  naming something correctly is not evidence it's configured correctly.
