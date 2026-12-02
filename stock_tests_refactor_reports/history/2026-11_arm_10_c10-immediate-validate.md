---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 10: immediate validate (test_immediate_validate_1..10)
tags: button_validate, backorder wizard, immediate, test_transfer_flow, _receipt, _deliver, validate=False
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 964-1062; "User" = arm
---

- 10th cluster: **immediate validate**
  (`test_immediate_validate_1..10` + `test_validate_picking_without_picked_reservations`
  - 11 tests total). Flagged placement before writing any code: this is
  entirely `stock.picking.button_validate()` behavior (wizards, backorders,
  `UserError`s), not `stock.move`-level mechanics - matches bucket 1
  "Transfer flow" in the bucket plan, not bucket 2 "Moves & reservation"
  where `test_move_reservation.py` lives. User: "test_transfer_flow.py" -
  same reasoning as the putaway → `test_warehouse_routing.py` move earlier.
  Read all 11 archived tests in full before proposing a plan. Unlike the
  putaway/edit-done-line clusters, this one read as a deliberate coverage
  matrix (full/partial/unavailable availability × untracked/lot/serial
  tracking × single/multi-move × wizard/error outcomes) - closer in spirit
  to "basic in/out lifecycle" (`test_receive`/`_lot`/`_serial`, 3 kept
  variants of one concept) than to the redundant quant-characteristic edits
  trimmed in earlier clusters. Proposed keeping all 11 as close 1:1 ports,
  no merges/drops; User confirmed.
  Real-DB finding (1 test failed on first run): the archive's own `_6`
  stops at asserting the final `button_validate()` call returns a backorder
  wizard dict - it never actually processes that wizard or asserts
  `state == 'done'`. I over-extended the port with an unverified
  `assertEqual(state, 'done')` ending and it failed. Traced the real
  mechanism in `_pre_action_done_hook()` (`stock_picking.py` ~1292-1311):
  the "auto-pick every move in the picking" branch only fires when *no*
  move has been picked yet (`has_quantity and not has_pick`); since the
  lot-tracked move was explicitly marked `picked = True` earlier in the
  test (to get past an earlier `UserError`), the untracked move never gets
  auto-picked, so `_check_backorder()` correctly flags it as left over -
  hence the wizard. Fixed the assertion to match the archive's own stopping
  point and documented why in the docstring, rather than inventing an
  ending the archive never verified either.
  Also simplified while writing: `_7`'s archived version creates an
  unrelated scrap action before the UserError assertion - doesn't affect
  the delivery's own reservation state (the product never had stock to
  begin with), an unused decoy. Dropped it, same spirit as the putaway
  `closest_location` decoy cleanup.
  On review, User asked for two more changes:
  - "try to use the receipt helper rather than _create_picking when
    possible" - simplified `_5` (both halves, including wrapping the
    `UserError`-raising half directly in `assertRaises(UserError):
    self._receipt(...)`, since an exception from inside a helper
    propagates out exactly like a direct call would), `_7` (now a
    one-liner: `with self.assertRaises(UserError): self._deliver(...)`),
    and `_9` (`self._receipt(moves=[...])` directly, no manual
    confirm/validate). Left on manual `_create_picking()` +
    `action_confirm()`/`action_assign()`/`button_validate()` control:
    `_1`, `_3`, `_4`, `_6`, `_8`, `_10`,
    `test_validate_picking_without_picked_reservations` - each of these
    specifically asserts `action is True`/inspects a wizard action, or
    interleaves manual `picked`/lot assignment between confirm and
    validate; using the helper there would silently swallow the exact
    behavior under test.
  - "seond could be test_backorder" - renamed `_2`'s port
    (`test_validate_partially_available_picking_opens_backorder_wizard`) to
    `test_backorder_wizard_opens_on_partial_availability`, matching the
    `test_backorder_*` naming convention already established in
    `TestMoveReservationMultiStep` (`test_backorder_pick_without_reference_pushes_its_own_ship`
    et al.).
  11 new tests total in `test_transfer_flow.py` (`TestTransferFlow`), 216
  lines. Real DB run: 11/11 passing, 0 errors, ~1,369 queries, ~1.70s.
  Combined with `test_move_reservation.py` + `test_warehouse_routing.py`:
  75/75 passing, 0 errors, ~8,411 queries, ~9.24s. Reports/dashboard
  updated to match (`test_move.md`'s new "immediate validate" section has
  the full per-test table; `00_MASTER_SUMMARY.md` §1 now lists 3 buckets
  with real content).
  Follow-up from User, same cluster: "why did you use receipt in
  test_validate_fully_available_picking_processes_directly" - clarified
  that was just a local variable name (semantically "an incoming picking"),
  not the `_receipt()` helper; that test stayed on manual
  `_create_picking()` control specifically to inspect `button_validate()`'s
  return value. Then: "you can update the receipt to be able to validate
  or not since we will use it massively" - extended `_receipt`/`_deliver`
  in `common.py` with a `validate=True` flag (mirroring `_in_move`/
  `_out_move`'s existing one: `False` leaves the picking created but not
  confirmed/assigned/validated, for tests needing manual control in
  between). Then switched every remaining direct
  `_create_picking(self.picking_type_in/out, ...)` call in
  `test_transfer_flow.py` over to the extended helper with
  `validate=False` (6 of the file's 11 tests) - the one exception being
  the internal-transfer test, which has no `_transfer`-equivalent helper.
  `common.py` grew 329 → 343 lines. See process point 5 above for the
  general guidance this prompted ("don't be afraid to update the common if
  it would be generic and has a lot of impact").
  Two more changes on a further review pass: User: "You can merge
  test_validate_untracked_serial_receipt_requires_serial_numbers and
  test_validate_tracked_receipt_without_lots_required_auto_fulfills" -
  both set the same `use_create_lots`/`use_existing_lots` toggle and
  validated a tracked receipt, just checking the error side (`_5`, serial
  alone) vs. the success side (`_9`, serial+lot together) separately.
  Merged into `test_validate_tracked_receipt_requires_lots_unless_picking_type_waives_it`,
  keeping `_9`'s richer receipt (serial+lot together) for the success half.
  Then: "You can drop test_validate_picking_with_nothing_picked_raises_error
  too specific and duplicate" - dropped it entirely (its "nothing to
  validate" `UserError` was already shown by the plain unavailable-picking
  test). Final count for this cluster: 11 archived → 9 kept, 1 dropped, 1
  merge. 9 tests, 183 lines. Real DB run: 9/9 passing, 0 errors, ~1,229
  queries, ~5.14s. Combined with `test_move_reservation.py` +
  `test_warehouse_routing.py`: 73/73 passing, 0 errors, ~8,283 queries
  (runtime fluctuates with machine load - query count is the stable
  figure). Reports/dashboard updated to match.
