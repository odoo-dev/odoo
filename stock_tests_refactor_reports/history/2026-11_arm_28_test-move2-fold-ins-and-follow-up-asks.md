---
who: arm
when: 2026-11 (undated)
scope: test_move2 follow-ups: fold-ins, comparison-doc links, test_mto_moves revived, no-backorder, chain returns, single-step return, serial at delivery, merges
tags: fold, merge key, never attributes, test_no_backorder_1, returns, return_picking_type_id, single-step return, serial at delivery, test_comparison_review, procure_method by position
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2532-2796; "User" = arm
---

- Follow-up 3 to the `test_move2.py` triage: User noticed how many of the
  48 dropped tests there were ("a lot of tests... heavy overload for a
  small gain") and asked to check whether any could be folded as an extra
  assertion onto an existing test instead of staying dropped - same spirit
  as the 2 merges already done during the original pass
  (`test_merge_moves_2`→`test_same_product_moves_in_a_picking_merge_on_confirm`,
  `test_empty_moves_validation_2`→`test_validate_picking_with_only_zero_demand_moves`).
  Went through every dropped row in `test_move2.md` looking for a
  genuinely-distinct residual lesson with a cheap, non-disruptive host.
  Found and folded 2:
  - `test_merge_moves_never_attributes` (a real, distinct merge-key
    nuance - `never_product_template_attribute_value_ids` is part of what
    makes two moves "the same" for merging, same as `product_id` - judged
    too narrow for its *own* test given the core merge mechanic was
    already covered, but cheap as one more move + one more assertion) →
    folded into `test_same_product_moves_in_a_picking_merge_on_confirm`
    (`test_transfer_flow.py`): added a 4th move, same product but a
    no-variant attribute value the others don't carry, confirming it
    doesn't merge with them either.
  - `test_unreservation_on_qty_decrease` (dropped as a dup of
    `test_reservation_updates_with_move_quantity`'s own "shrinking
    unreserves in reverse removal-strategy order" lesson - except that
    test, as written, only ever *grows* `move.quantity`, never shrinks it,
    so the "reverse order" half of its own docstring wasn't actually
    exercised) → extended `test_reservation_updates_with_move_quantity`
    itself (`test_move.py`) with one more step: after growing 1→8 across 4
    quants/lots/a package, shrink back to 4 and assert the two
    *last*-reserved lines (the single-unit lot3 line, and the packaged
    lot2 line) are the ones that disappear first - reusing the exact same
    fixture already built, not a new one.

  Considered and rejected 2 more for not actually being cheap once
  checked against the candidate host's own ending:
  - `test_no_backorder_1`'s unique bit ("cancelling a backorder doesn't
    disturb the ship it had already pushed") needs the *same* backorder
    pick that `test_backorder_pick_without_reference_pushes_its_own_ship`
    goes on to *validate* (to demonstrate the second ship) - cancelling it
    instead would contradict that test's own ending, not extend it; no
    other kept test has a push chain + backorder shape to host it instead.
  - `test_mto_moves_return_extra`'s unique bit ("returning more than was
    delivered merges the excess back into existing demand, capped at what
    was actually delivered") - no kept return test's own ending left room
    for a second return step without the same kind of conflict, and
    forcing a brand-new test for it would be exactly the "small gain, not
    worth it" problem User was pointing at in the first place.
  - `test_mtso_mto_adjust_01` (the `mts_else_mto` rule option) isn't a
    fold candidate at all in this sense - the archived test itself only
    ever exercised the *boring* branch (enough stock, nothing interesting
    happens); there's no existing assertion to extend, the *interesting*
    branch was simply never written. Noted as a possible future gap, not
    pursued here (out of scope for "fold what already has a lesson").

  No new test methods added - `test_transfer_flow.py`/`test_move.py` keep
  their existing counts, only 2 existing tests grew by a few lines each.
  Verified: both touched tests pass in isolation; full `/stock` tag
  **163/163 passing, 0 errors** (unchanged from the prior baseline, as
  expected - no new tests, no regressions).

- Doc-tooling pass on `test_comparison_review.html` (no test code touched,
  report-only): User asked to scope how far the "rename back to the
  original short name" idea should go
  (`AskUserQuestion`→"every test in the whole stock test-suite refactor so
  far") but then reversed it mid-answer ("Forget that keep the current
  naming") - so only the earlier, explicitly-requested
  `TestStockMoveMultiStepPull` rename (the 5 tests back to
  `test_mto_moves`/`test_mto_to_mts`/`_2`/`_3`/`test_mto_moves_transfer`,
  see the Follow-up 2 entry above) stands; nothing else was renamed.
  Then User separately flagged that dropped rows in
  `test_comparison_review.html` were missing their "closest existing
  test" as an actual clickable link. Added a stable `id="row-<old
  name>"` anchor to all 252 test rows and turned every "closest existing
  coverage" mention into a real `<a href="#row-...">` jump link (a small
  inline `<script>` expands the target's own `<details>` plus every
  ancestor cluster and briefly flashes it on navigation). Found and fixed
  along the way: a few of these mentions were themselves stale (the
  referenced test had been renamed again in a *later* pass, e.g.
  `test_delivery_slip_aggregated_lines_with_canceled_move_and_packaging`'s
  prose still said `..._via_backorder_or_cancel`, but the real current
  name - after the "cancel" half was dropped - is
  `test_aggregated_quantities_reflect_undelivered_quantities_via_backorder`;
  similarly `test_pick_pack_ship_return`'s and
  `test_2_steps_delivery_reaches_customer_subloc`'s mentions pointed at
  pre-rename names). Reviewed all 53 dropped rows that had no
  closest-tag at all; found 5 more genuine single-target matches worth
  linking (`test_edit_reserved_move_line_8`,
  `test_edit_done_move_line_12`,
  `test_validate_picking_without_picked_reservations`,
  `test_skip_putaway_if_dest_loc_set_by_user`, `test_serial_lot_ids`) -
  the other ~47 legitimately have no single closest test (a cluster, a
  combination of mechanics, or a standalone implementation-detail/ACL
  drop) and were deliberately left unlinked rather than forcing a match.
  One known gap left open: `test_out_3`'s existing "closest" mention
  (`test_increasing_demand_past_available_stock_ships_partial_asap`) has
  no row of its own in the document at all (that test was apparently
  never given its own entry), so it can't be linked - noted, not fixed.
  No content in `00_MASTER_SUMMARY.md`/`test_move.md`/`test_move2.md`
  needed touching (they already key everything by the *original* test
  name, so they were never stale the way the comparison doc's prose
  mentions were).

- User caught that `test_mto_moves` itself was wrongly left dropped: "it
  should not [be]. Use the pull class and reproduce it." Reproduced the
  real archived lesson (10 in stock, pick → ship, ship becomes assigned
  once the pick is done, then a partial ship transfer creates a
  backorder) in `TestStockMoveMultiStepPull`, using `self._sell()` the
  same way the other 4 revived tests there do. This collided with the
  5th, genuinely-new test already sitting on that name (the "pick and
  ship both exist upfront, already linked" premise) - renamed that one to
  `test_pull_rules_create_both_steps_linked_upfront` (no original
  equivalent to revert to, so it keeps a descriptive name per the
  established convention) and gave `test_mto_moves` back to the real
  reproduction. One assertion had to change from the archived original:
  the backorder comes back `'confirmed'` in the archive (push setup,
  never actually verified before dropping), but empirically or under the
  real all-pull chain it's `'assigned'` instead - the remaining 5 units
  are already physically sitting at the output location, delivered by
  the pick, so the backorder reserves immediately rather than needing a
  separate assign pass. Verified: isolated `TestStockMoveMultiStepPull`
  6/6, full `/stock` tag 164/164 (up from 163).

- User flagged `test_no_backorder_1` (dropped during the fold-in pass,
  see Follow-up 3's rejected candidates) and asked whether we actually
  have coverage for the real "choose no backorder" premise: does
  declining the backorder wizard genuinely create *no* picking at all for
  the remainder (as opposed to creating one and then cancelling it,
  which is what the archived test actually exercised despite its name -
  see its real body: it calls `_action_done()` directly, which *always*
  makes a backorder, then separately `action_cancel()`s it afterward).
  Checked: `common.py` already has both `_validate_move(backorder=False)`
  and `_process_backorder_wizard(action, cancel_backorder=True)` ready
  for exactly this, but neither was ever actually called with that
  argument anywhere in the suite - genuinely untested. Added
  `test_declining_the_backorder_wizard_creates_no_picking` in
  `test_transfer_flow.py`, right after its "keep backorder" sibling
  `test_backorder_wizard_opens_on_partial_availability` (same setup: 5 in
  stock, 10 demanded), asserting no backorder picking exists afterward,
  the move itself is `done` at quantity 5, and its own `product_uom_qty`
  demand stays at 10 (untouched, so a later replenishment could still
  pick up the rest). Verified: passes in isolation and against the full
  `/stock` tag - 165/165 (up from 164).

- User asked to complete `test_returning_each_leg_of_a_chain_separately_links_the_returns`
  (test_transfer_flow.py) to actually *process* both returns, not just
  create and link them - "with a lot to ensure it's reserved between
  return." Switched it to `self.product_lot`, and while writing this
  found two real mechanics that needed handling (confirmed via a
  throwaway probe, `test_probe_return.py`, deleted afterward):
  - A freshly-created return move's own `product_uom_qty` is **0** by
    default (`_prepare_return_move_default_values`:
    `move_id.quantity if not self.show_return else 0`, and `show_return`
    defaults `True`) - it has to be set explicitly to the quantity being
    returned, exactly like the archived original (`test_pick_ship_return`)
    and the already-kept `test_return_suggests_the_lots_actually_taken_by_the_picking`
    both already do. Missing this made both returns look "fully assigned"
    with zero actual lines (0 - 0 = nothing missing).
  - The customer-side return (`return_ship`, source = an external
    `usage='customer'` location) bypasses reservation entirely
    (`_should_bypass_reservation`) - `action_assign()` creates a blank
    move line at the full quantity but can't know which lot is coming
    back, so the lot has to be set by hand on the line afterward (same as
    any move sourced from outside the warehouse, e.g. a receipt). The
    pick-side return (`return_pick`, source = Output, an internal
    location) reserves normally and picks up the correct lot
    automatically, once `return_ship` has actually delivered it there.
  - While building this, discovered (and had to explicitly disable, via
    `ship.picking_type_id.return_picking_type_id = False`, matching the
    archived original) that `ship._create_return()` otherwise defaults to
    the warehouse's own Receipts type - a *single-step* return straight
    from the customer back to stock, skipping Output and the pick leg
    entirely - see the next entry below.

  Verified: passes in isolation and against the full `/stock` tag.

- User then asked: "Do we have a test in multi step that return in a
  single step like `test_pick_pack_ship_return`?" Re-reading that
  archived test's real body (not just its triage summary) showed its
  actual distinguishing premise had been mis-triaged, the same way
  `test_mto_moves` was: it was marked "a deeper, redundant variant of
  `test_pick_ship_return`", but it actually tests the *opposite*
  mechanic - `test_pick_ship_return` explicitly clears
  `return_picking_type_id` to force a leg-by-leg return, while
  `test_pick_pack_ship_return` leaves the *default* alone, so
  `_create_return()` goes straight to the warehouse's Receipts type and
  returns the whole chain in **one** picking (confirmed by its own code
  comment: `"return in one step(4)"`). Confirmed via grep this default
  single-step path had zero coverage anywhere in the current suite.
  Added `test_returning_the_whole_chain_at_once_skips_the_pick_leg` right
  after the leg-by-leg test, asserting the single return's move goes
  customer → stock directly, is linked as the ship's own `move_dest_ids`,
  and has no `move_dest_ids` of its own (nothing downstream needs it).
  Verified: full `/stock` tag 166/166 (up from 165).

- User also asked to fix `test_merge_move_mto_mts_does_not_merge`
  (test_transfer_flow.py): "you can use the sell to generate the initial
  ship in MTO (closer than reality). You should not need a stock manager
  to create the second move." The test had been hand-wiring
  `procure_method = 'make_to_order'` directly onto a move (the forbidden
  pattern, process point 13) instead of getting there through a real
  procurement. Switched to the same pattern as the MTO/resupply test in
  `test_warehouse_routing.py`: activate `stock.route_warehouse0_mto` on
  the product (inactive by default, same "check the MTO checkbox for
  real" gotcha), then `self._sell()`. Learned along the way *why* the
  simpler all-pull-chain approach from `TestStockMoveMultiStepPull`
  doesn't generalize here: a rule's `procure_method` isn't derived from
  its `action` (pull/push) at all - `stock_warehouse.py`'s
  `_get_rule_values()` hardcodes it by *position* in the routing list
  (`first_rule and 'make_to_stock' or 'make_to_order'`), set once at
  rule-creation time. So the *second* rule in any multi-step chain is
  already `make_to_order` by construction, pull or push - but a
  single-step (`ship_only`) warehouse only ever has one (first) rule, so
  `_sell()` there is always `make_to_stock` regardless, which is exactly
  what this test's own plain 1-step setup hit. The product-level MTO
  route sidesteps that entirely (it's its own standalone single rule,
  always `make_to_order`). For the second move, swapped the raw
  `self.env['stock.move'].with_user(self.user_stock_manager).create(...)`
  for the existing `self._create_move()` helper (already wraps
  `with_user(self.user_stock_manager)` internally, so the test itself
  doesn't need to) - `procure_method` wasn't set at all since
  `'make_to_stock'` is already the field's own default. Verified: full
  `/stock` tag 166/166 (up from 165, same run as the single-step-return
  addition above - no count double-added).

- User asked: "Do we have a test that receive serial without lot and
  then assign the lot name at the delivery and ensure it has no quants
  in stock at the end?" Checked - we didn't (nearest things were
  `test_validate_tracked_receipt_requires_lots_unless_picking_type_waives_it`,
  which only covers the *receipt* half, and a long-dead legacy archived
  test using the removed `stock.pack.operation` model that never even
  asserted the final zero-quant state). Verified the mechanics via a
  throwaway probe (`test_probe_serial.py`, deleted after) before writing
  anything: a serial product received with no serial assigned (picking
  type's `use_create_lots`/`use_existing_lots` both off) sits as one
  ordinary `lot_id=False` quant; reserving a delivery against it reserves
  fine with `lot_id`/`lot_name` both empty on the line; naming it only
  works by setting the move line's `lot_id` to a freshly-created
  `stock.lot` directly - setting `lot_name` instead on an *outgoing* line
  is silently ignored (only honored on receipt-side lines) and
  `button_validate()` still raises "You need to supply a Lot/Serial
  Number". Added
  `test_assigning_the_serial_only_at_delivery_still_clears_stock` in
  `test_lot_serial.py`, right after
  `test_creating_a_lot_from_a_picking_that_disallows_it_raises` (same
  "lot assignment mechanics" territory). Verified: passes in isolation
  and full `/stock` tag 167/167 (up from 166).

- User asked `test_multistep_reception_merges_moves_sharing_a_reference`
  (test_move.py) to explicitly ensure only a single merged move exists,
  rather than relying solely on the indirect
  `receipt_2.move_ids.move_dest_ids == receipt_1.move_ids.move_dest_ids`
  equality to imply it. Added `self.assertEqual(len(input_move), 1)`
  right after it's first fetched. No new test, tiny one-line addition -
  skipped the usual tracking-doc delegation for this one. Verified: full
  `/stock` tag still 167/167.

- User observed `test_multistep_reception_merges_moves_sharing_a_reference`
  and `test_backorder_pick_merges_into_existing_ship`
  (both `TestStockMoveMultiStep` in test_move.py) are similar - confirmed:
  same end state (shared reference → one merged move, not two) but
  reached via different mechanisms/timings (confirm-time sibling-move
  merge vs. a later push finding and merging into an already-existing
  picking) - User: "keep them both," just asked to place them next to
  each other. Moved `test_multistep_reception_merges_moves_sharing_a_reference`
  to immediately follow `test_backorder_pick_merges_into_existing_ship`
  (pure reposition, no content change). Verified: isolated class 11/11.

