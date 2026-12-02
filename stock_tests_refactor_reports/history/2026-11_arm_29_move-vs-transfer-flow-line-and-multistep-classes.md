---
who: arm
when: 2026-11 (undated)
scope: which tests belong in test_move.py vs test_transfer_flow.py (moved then rolled back), unlink tests, immediate transfer, MultiStep classes in test_warehouse_routing/test_transfer_flow
tags: dividing line, test_transfer_flow, test_move, rollback, TestWarehouseRoutingMultiStep, TestTransferFlowMultiStep, unlink, immediate transfer, truncated read, reception_steps, delivery_steps
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2797-3087; "User" = arm
---

- User then raised a bigger structural point: "there is a lot of tests
  from test_move2 that use picking in test_move but when it uses picking
  it should be in transfer_flow test file" - i.e. tests whose origin was
  the OLD `test_move2.py`, ported into the NEW `test_move.py`, that use
  `stock.picking` and so belong in `test_transfer_flow.py` instead per
  each file's own stated scope (test_move.py = bare `stock.move`
  mechanics; test_transfer_flow.py = `stock.picking`-level behavior).
  Dispatched a research-only fork to enumerate the exact list before
  touching anything (cross-referencing test_move.md/test_move2.md and,
  where ambiguous, `git show master:addons/stock/tests/test_move{,2}.py`
  for ground truth on origin). Findings, **not yet acted on** - reported
  to User, awaiting a go-ahead before moving anything:
  - **Whole class, move entirely**: `TestStockMoveMultiStepPull` (all 6
    tests - test_move2.py origin, entirely picking-based via its own
    `_sell()`/pull-chain `setUpClass`).
  - **Individual tests in `TestStockMoveMultiStep`** tracing to
    test_move2.py: `test_multistep_reception_merges_moves_sharing_a_reference`,
    `test_pushed_delivery_does_not_merge_across_different_partners`,
    `test_editing_done_pick_quantity_updates_ships_reservation`,
    `test_editing_done_pick_lot_updates_ships_reservation`,
    `test_multistep_reception_does_not_merge_moves_without_a_shared_reference`
    - the other 6 tests in that same class trace to the OLD
    `test_move.py` instead (`test_link_assign_*`/`test_multi_step_update`),
    out of scope for this specific ask.
  - **Flagged, explicitly out of scope**: a handful of tests in the
    bare-move `TestStockMove` class that incidentally use picking APIs
    too (`test_receive_with_owner_carries_owner_to_quant`,
    `test_reservation_priority_follows_deadline_before_scheduled_date`,
    `test_validating_an_unrelated_move_reassigns_a_waiting_move`,
    `test_reservation_method_controls_when_scheduler_auto_assigns`,
    `test_move_line_location_defaults_from_its_move_or_its_picking`,
    `test_move_line_destination_location_survives_further_edits`,
    `test_forcing_exact_quantity_keeps_rounding_remainder_valid`) but
    confirmed OLD `test_move.py` origin, not test_move2.py - noted as a
    possible separate future pass, not this one.

  Meanwhile, two more small additions landed in the same exchange:
  - `test_unlink_move_1` (new, `TestStockMove`, "Basic in/out lifecycle"
    section): User wanted the archived `test_unlink_move_1` kept but
    simplified ("No need for a picking") and refocused on "ensure there
    is no logic added to prevent it" - i.e. a bare reserved move can
    still be freely unlinked. Checked `stock.move.unlink()` and its
    `@api.ondelete` guard (`_unlink_if_draft_or_cancel`): it only blocks
    deletion of a move that's *chained* (has `move_orig_ids`/`move_dest_ids`)
    and not draft/cancel - a standalone move has nothing to trip that, so
    it reserves then unlinks cleanly, releasing the reservation back to
    available stock.
  - `test_unlinking_a_reserved_picking_releases_its_reservation` (new,
    `test_transfer_flow.py`, new "Deleting a picking" section): same ask,
    one level up - "I would like to be able to delete a picking easily."
    `stock.picking.unlink()` cancels its moves before unlinking them, and
    `stock.move.line`'s own guard (`_unlink_except_done_or_cancel`) only
    blocks deleting lines already in `'done'`/`'cancel'` state - so a
    picking that hasn't been validated yet (even if fully reserved)
    deletes cleanly too. (A *done* picking's lines would still correctly
    hit that guard and refuse - not separately tested here, this pass
    only covers the "still easy" claim User actually asked about.)

  Verified: both new tests pass in isolation; full `/stock` tag
  **169/169 passing, 0 errors** (up from 167).

- User asked `test_immediate_transfer` (test_move2.py origin, archived
  `TestSinglePicking`) to be kept, but validated by calling
  `button_validate()` directly with no explicit `action_confirm()`/
  `action_assign()` first - confirmed `button_validate()` already does
  both internally for a draft picking (`draft_picking...action_confirm()`
  near its own top, which itself runs `_filtered_for_assign()._action_assign()`),
  so this is genuinely just "one call does it all," not a shortcut around
  anything. Then User asked to also fold in the archived sibling
  `test_immediate_picking_with_lot`'s lesson (a lot/serial name assigned
  directly on `move_line_ids` at creation, bypassing demand/reserve
  entirely) into the SAME test rather than as a separate one - switched
  the whole test from a plain-product delivery to a serial receipt built
  via `move_line_ids=[Command.create({..., 'lot_name': ...})]` passed
  straight to `_create_picking(moves=[], move_line_ids=[...])` (not
  nested inside a move dict - that silently produced an orphan line with
  no `picking_id` back-reference, 0 lines on the picking; needs to be a
  picking-level `move_line_ids` key so Odoo auto-derives the move from
  the line, matching the archive's own mechanic exactly). Empirically
  caught along the way: such a picking is `'assigned'` immediately on
  creation (matching the archived test's own first assertion, which I'd
  initially assumed meant `'draft'` and had to correct). Placed in
  `test_transfer_flow.py`'s "Immediate validate" section, right after
  `test_validate_fully_available_picking_processes_directly` (that one
  explicitly calls confirm+assign first to show the no-backorder-wizard
  path; this one shows the "skip them entirely" path as a deliberate
  contrast). Verified: full `/stock` tag **170/170 passing, 0 errors**
  (up from 169).

- User spotted a doc bug: `test_picking_destination_from_operation_type_and_contact`/
  `test_picking_source_from_operation_type_and_contact` showed `badge-kept`
  in `test_comparison_review.html` but their `col-new` code panel said
  "(dropped, no replacement identified)" - a stale/incomplete row from
  whatever pass first ported them. Fixed both (real code + correct
  `row-new` name). Swept the whole doc for the same `kept` +
  `code-empty` pattern and found two more real inconsistencies, both
  fixed: `test_initial_demand_4` (genuinely kept, but split into
  `test_increasing_demand_past_available_stock_ships_partial_asap`/
  `_waits_all_at_once` - the row had never been updated to reflect that
  later split) and `test_picking_deadline_excludes_cancelled_move`
  (genuinely deleted per its own "why" text and `test_move.md` - badge
  wrongly said `kept`, fixed to `dropped`). Report-doc-only fix, no test
  code touched. HTML re-validated clean, all 33 cross-reference links
  intact.

- User asked `test_replenish_wizard_resupplies_from_another_warehouse`
  (`test_warehouse_routing.py`) to also confirm a delivery gets created
  at the *other* warehouse, linked to the receipt - not just that a
  receipt exists. Added the same linkage assertions already established
  in the richer sibling test
  `test_sale_need_on_mto_resupplied_product_pulls_a_linked_receipt`
  (`other_warehouse_delivery.move_ids == receipt.move_ids.move_orig_ids`
  and the reverse `move_dest_ids`), without going as far as that test
  does in actually validating the chain end to end - User only asked for
  the linkage to be confirmed, not the full flow. Verified: full
  `/stock` tag still **170/170 passing, 0 errors** (no new test, one
  existing test extended).

- User asked `test_transparent_push_rule_updates_the_move_itself`
  (`test_warehouse_routing.py`) two small cleanups: use `common.py`'s
  `_create_location()` helper instead of a raw `self.env['stock.location'].create()`,
  and reuse `self.product` instead of creating a dedicated one. The
  location needed care: the test's own comment explains it deliberately
  must NOT be a child of `self.stock_location` (the push rule would
  match its own output and loop forever) - `_create_location()` defaults
  its parent to `self.stock_location`, so passed
  `parent_location=self.warehouse.view_location_id` explicitly (the
  warehouse's own top-level view location, an ANCESTOR of stock, making
  the new location a sibling rather than a descendant). Tiny cleanup,
  no new test - skipped the usual tracking-doc delegation. Verified:
  full `/stock` tag still **170/170 passing, 0 errors**.

- User asked `test_forecasted_location_propagates_through_a_push_chain`
  (`test_warehouse_routing.py`) to use `self._sell()` with the final
  (sub-)location instead of hand-wiring `forecasted_location_id` directly
  onto a raw pick move dict - "a more classic behavior." Checked
  `stock_rule.py`'s `_get_stock_move_values()`: `forecasted_location_id`
  is already always set by the framework itself, to whatever the
  *procurement's own requested destination* was
  (`move_values['forecasted_location_id'] = location_dest_id.id`) - never
  something a caller sets by hand in reality. Confirmed `_get_rule()`
  still matches the generic "ship to Customer" rule when procuring
  directly for a sub-location of Customer (it walks the location
  hierarchy upward, checking each ancestor in turn), so selling to that
  sub-location is enough on its own - no manual `forecasted_location_id`
  needed at all. Extended `common.py`'s `_sell()` with an optional
  `location` override (defaults to `self.customer_location` as before) to
  make this callable at all; this is a shared helper so re-ran the *full*
  `/stock` tag, not just the one test, as the regression check. Also
  checked whether this test could fold into another one (User asked
  directly) - `forecasted_location_id` isn't touched anywhere else in the
  suite, and the two neighbouring push-rule tests exercise different
  mechanics (sublocation-of-*source* matching vs. final-destination
  propagation) - no clean host found, left it standalone. Verified: full
  `/stock` tag still **170/170 passing, 0 errors**.

- User asked, prompted by `test_push_rule_source_location_follows_its_own_rule_not_just_the_original_destination`'s
  own per-test `reception_steps: 'two_steps'` write, for a new class in
  `test_warehouse_routing.py` dedicated to a genuinely multi-step
  configuration, with the tests that actually need one moved inside -
  mirroring `test_move.py`'s own `TestStockMoveMultiStep`/
  `TestStockMoveMultiStepPull` pattern. Added
  `TestWarehouseRoutingMultiStep` (right after `TestWarehouseRouting`,
  before `TestWarehouseRoutingMultiCompany`), with a shared `setUpClass`
  setting both `delivery_steps: 'pick_ship'` AND `reception_steps:
  'two_steps'` at once (the three tests moved in need one or the other,
  never both at once, and the two settings are independent - no
  conflict). Moved in all three tests in the old "Push rules" section
  that reconfigured the warehouse themselves:
  `test_push_rule_triggers_from_a_sublocation_of_its_source`,
  `test_forecasted_location_propagates_through_a_push_chain`,
  `test_push_rule_source_location_follows_its_own_rule_not_just_the_original_destination`
  - dropping each one's own now-redundant `self.warehouse.with_user(...).write(...)`
  call. Left `test_push_rule_triggers_a_new_move_on_action_done` and
  `test_transparent_push_rule_updates_the_move_itself` behind in
  `TestWarehouseRouting` (they force a push via a custom route directly,
  no multi-step warehouse config needed at all) - and did NOT touch
  `TestPutaway`'s own `test_putaway_rule_applies_on_pushed_move`, which
  also sets `reception_steps: 'two_steps'` but lives in a different
  class/thematic section (storage/putaway, not push-routing) - out of
  scope for this specific ask. Verified: isolated run of both
  `TestWarehouseRoutingMultiStep` + the remaining `TestWarehouseRouting`
  8/8; full `/stock` tag still **170/170 passing, 0 errors** (pure
  reorganization, no test count change).

- User asked for the same treatment on `test_transfer_flow.py`, naming
  `test_description_picking_follows_product_through_a_multistep_chain`
  as an example. Added `TestTransferFlowMultiStep` (appended at file
  end), shared `setUpClass` bundling both `delivery_steps: 'pick_ship'`
  AND `reception_steps: 'two_steps'` at once (mirroring
  `test_move.py`'s own pre-existing `TestStockMoveMultiStep`, which
  already does the same). Moved in the 4 tests that reconfigured the
  warehouse themselves: `test_mto_partial_return_unreserves_the_downstream_ship`,
  `test_returning_each_leg_of_a_chain_separately_links_the_returns`,
  `test_returning_the_whole_chain_at_once_skips_the_pick_leg` (all three
  from the "Returns" section, `delivery_steps`), and
  `test_description_picking_follows_product_through_a_multistep_chain`
  (from "Picking/move description", `reception_steps`) - dropping each
  one's own now-redundant warehouse-reconfiguration call.

  First attempt bundled both settings and broke
  `test_returning_the_whole_chain_at_once_skips_the_pick_leg`: its own
  assertion (`return_ship.move_ids.location_dest_id ==
  self.stock_location`) assumes the Receipts type's own default
  destination is stock directly, which only holds under 1-step
  reception - under the class's 2-step reception it becomes the input
  location instead, a real collision between the two bundled settings
  this time (unlike `test_warehouse_routing.py`'s version, where no
  test's own assertion happened to depend on the other setting's
  default). First fix attempt split the two settings apart (delivery in
  the shared setUpClass, reception set individually only in the one test
  that needs it) - User explicitly preferred the other direction instead:
  "Keep reception and delivery in two step. Instead adapt the failing
  test and set the receipt in one step there." Reverted to the bundled
  setUpClass and instead added
  `self.warehouse.with_user(self.user_stock_manager).write({'reception_steps': 'one_step'})`
  as the first line of the one failing test, overriding the class
  default back down just for that one assertion. **Lesson for next
  time**: when bundling two independent warehouse settings into one
  shared `setUpClass` for a new multi-step class, check whether any
  moved test's own assertions implicitly depend on the *other* setting's
  default behavior (not just its own) before assuming bundling is safe -
  verify by running the whole new class together, not test-by-test.

  Verified: isolated `TestTransferFlowMultiStep` + remaining
  `TestTransferFlow` 36/36; full `/stock` tag still **170/170 passing,
  0 errors** (pure reorganization, no test count change).

  Follow-up prompt: "Go for the next file. Don't forget to avoid
  overlapping of tests a maximum" - scanned every remaining non-archive
  file (`test_batch_wave.py`, `test_inventory_adjustment.py`,
  `test_lot_serial.py`, `test_packaging.py`, `test_reporting.py`,
  `test_scrap.py`) for any scattered `delivery_steps`/`reception_steps`/
  multi-step picking-type usage - found none anywhere. This
  consolidation pattern is now applied everywhere it was actually
  needed across the whole suite. Asked User to clarify whether "next
  file" meant something else (e.g. the still-pending
  test_move2-origin-picking-tests-out-of-test_move.py reorganization
  from a few follow-ups back) rather than guessing.

- User confirmed: yes, that pending reorganization - "Yes, go ahead and
  move them." Moved `TestStockMoveMultiStepPull` (whole class, 6 tests)
  entirely into `test_transfer_flow.py`, and merged the 5 flagged
  individual `TestStockMoveMultiStep` tests into the existing
  `TestTransferFlowMultiStep` (with section comments mirroring the
  original file's organization, and the 3 that referenced a
  `self.picking_type_pick` alias rewritten to `self.warehouse.pick_type_id`
  directly for consistency with that class's existing style, since it
  doesn't define that alias). While removing `TestStockMoveMultiStepPull`
  from `test_move.py`, caught a real pre-existing bug along the way: an
  earlier `Read` of that class (for an unrelated task, limited to a line
  range) had been truncated one line short of the file's actual end,
  silently clipping `test_mto_moves_transfer`'s own final assertion
  (`self.assertEqual(output_quant.reserved_quantity, 10)`) out of every
  mental model of that test since - the line was still physically in the
  file the whole time, just never seen. First removal attempt dropped
  everything up to the assertion actually read, leaving this one line
  behind as a dangling, out-of-scope orphan at module end (referencing an
  undefined `output_quant` - would have been a `NameError` if accidentally
  left there, though it never got the chance to run since the whole class
  was mid-move). Caught via `wc -l`/`tail` sanity-checking the file length
  after the edit rather than trusting the diff alone - **lesson**: when
  truncating or moving a whole class via a line-range `Read`, verify the
  file's real total line count matches what was read before treating that
  as "the whole thing," especially near a file's own end where there's no
  following content to catch a short read.

  User then reversed course entirely: "Rollback. Move them back to
  test_move. It includes some picking but it mainly focus on stock.move
  behavior, so they were at the correct place." This sets the real
  dividing line going forward, more precise than the "uses `stock.picking`
  APIs" heuristic the original research fork used: **a test belongs in
  `test_transfer_flow.py` only if its own focus is `stock.picking`/
  backorder behavior and the links between pickings - not `stock.move`
  behavior that merely happens to go through a picking along the way**.
  By that sharper criterion, `TestStockMoveMultiStep`/
  `TestStockMoveMultiStepPull`'s own tests (reservation/procure_method/
  state propagation ACROSS a chain of moves) are genuinely move-focused,
  even though every one of them necessarily creates and validates
  pickings to get there - so they belong in `test_move.py` after all.
  Reverted cleanly: `TestStockMoveMultiStepPull` restored whole into
  `test_move.py`, the 5 individual tests restored to their original
  position/order in `TestStockMoveMultiStep`, and `TestTransferFlowMultiStep`
  back to its prior 4-test shape - including properly fixing the
  truncated-read bug for good this time (the recovered assertion now
  sits correctly inside `test_mto_moves_transfer` in its restored home).
  Verified: isolated `TestStockMoveMultiStep` + `TestStockMoveMultiStepPull`
  + `TestTransferFlowMultiStep` 21/21; full `/stock` tag **170/170
  passing, 0 errors** - back to the exact same count as before this
  whole detour, confirming the rollback was clean.

