---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 18: user-set destination location surviving system overrides
tags: location_dest_id, override, putaway, group_stock_multi_locations
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1711-1796; "User" = arm
---

- 18th cluster: **user-set destination location surviving system overrides**
  (group B: `test_SML_location_selection`, `test_receive_more_and_in_child_location`,
  `test_skip_putaway_if_dest_loc_set_by_user` - 3 tests). Read all 3 in
  full before proposing anything: found the same docstring-vs-code gap
  already caught twice in the putaway cluster -
  `test_skip_putaway_if_dest_loc_set_by_user`'s docstring claims "putaway
  rules and storage categories enabled", but the test body never creates
  either - it can't actually be demonstrating putaway being skipped.
  Proposed: merge the first two (same "destination survives" lesson,
  `onchange` vs. `_action_done()` triggers) into one bare-move test in
  `test_move_reservation.py`; keep the third's two unrelated halves
  (destination survives `button_validate()` + receiving into a child
  location unblocks a delivery waiting on the parent location) as one
  picking-level test in `test_transfer_flow.py`, dropping the
  unsubstantiated putaway claim from its name. User: "Go with the plan."
  First implementation: `test_move_line_destination_location_survives_further_edits`
  (bare-move, Form onchange + a direct move-line write before
  `_action_done()`) plus `test_receiving_into_child_location_preserves_edit_and_unblocks_parent_reservation`
  (picking-level, both halves). Both verified passing.
  User, on review: "I think you can drop the test on picking level since
  it doesn't bring that much value on top of the ones on stock.move" -
  deleted it outright (and its now-unused `Command`/`Form` imports).
  Follow-up: "You could edit the test on stock.move to check the same
  behavior. Writing the dest loc of the move" - asking to fold the
  "unblocks a waiting move" lesson into the move-level test by writing
  `move.location_dest_id` (the move's own field) rather than editing a
  move line directly. Investigated the real mechanism behind
  `location_dest_id`'s `inverse='_set_location_dest_id'`
  (`stock_move.py` ~270-275) before writing anything: it skips
  recomputing a line's destination when the move's new `location_dest_id`
  is an *ancestor* of the line's current destination - i.e. writing a
  broader location on the move afterward doesn't reset an already more
  specific line destination. This is actually a cleaner, more real
  demonstration of the "survives" lesson than the original's direct
  move-line write - rewrote part of the test around it: create the move
  with `location_dest_id` set to the child location from the start, then
  write `move.location_dest_id = self.stock_location` (a real, different,
  broader value) and confirm the line keeps the child location.
  For the "unblocks a waiting move" half specifically: checked
  `_trigger_assign()` (`stock_move.py` ~2748) before assuming it would
  fire - it's only called from `stock.picking._action_done()` for
  incoming/internal picking types (`stock_picking.py` ~1057-1059), never
  from a bare `stock.move._action_done()`. Confirmed empirically with a
  throwaway probe test (added temporarily to `tests/__init__.py`, removed
  after): a bare move validating left a waiting move at `'confirmed'`,
  not `'assigned'`. Reported this back to User rather than silently
  writing an assertion that would fail or silently dropping the lesson -
  User's resolution: keep the lesson, but call `waiting_move._action_assign()`
  explicitly afterward instead of relying on an automatic re-trigger,
  showing the real point (a move reserving from a parent location can
  draw from stock sitting in a child location) without claiming an
  auto-trigger that doesn't exist at this level.
  Real-DB finding on the first attempt at the combined test: growing the
  quantity via `move.quantity = 3` (the move-level setter) went through
  `_set_quantity_done_prepare_vals()` and split into **two** move lines
  for a receipt (the same "receipt bypasses reservation, always falls
  through to a new line" fact found earlier in the move-line-aggregation
  cluster) - broke a later singleton-assuming assertion
  (`Expected singleton: stock.move.line(46, 47)`) since the new line's
  destination was computed fresh from the move's now-broader
  `location_dest_id` (not inheriting the child location at all). Fixed by
  writing `move.move_line_ids.quantity = 3` directly instead (a plain
  field write on the existing line, no business-logic recompute) -
  restores the single-line assumption and keeps both the ancestor-write
  assertion and the quantity bump on the same line.
  Two more follow-up requests from User, same test: "also check that if
  you have by default the stock location as dest and you update the move
  to use child loc, it should update the lines" - added the mirror-image
  check (a second move, left at its default `stock_location` destination
  after confirm, then written to `child_location` - line follows, since
  this direction isn't the ancestor-skip case). Then: "I think you should
  keep the initial statement but add another ones to assert both work.
  child to stock, don't change and stock to child update" - User wanted
  both directions kept as separate, explicit moves rather than one move
  walked through both transitions in sequence (my first attempt collapsed
  them onto a single move) - restored the original child-location-at-
  creation move (asserts writing an ancestor dest afterward doesn't change
  the line) alongside the new second move (asserts writing a child dest
  afterward does), both still inside the same test.
  Final: 3 archived tests → 1 new test (all three folded in - the picking-
  level test, once drafted, was judged not worth keeping as its own
  file entry). `test_move_reservation.py` now 1,347 lines, 64 tests total
  (`TestMoveReservation` 58 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, file tag: 58/58, full `/stock` tag: 121/121 passing, 0 errors.
  `test_move.py` triage progress now 151 of 170 (89%).

