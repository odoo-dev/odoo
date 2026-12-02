---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 12: initial demand / quantity editing (test_set_quantity, test_initial_demand)
tags: product_uom_qty, demand, quantity, move_type, shipping policy
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1198-1310; "User" = arm
---

- 12th cluster: **initial demand / quantity editing** (`test_set_quantity_1`,
  `test_initial_demand_1`, `test_edit_initial_demand_1/_2`,
  `test_initial_demand_3/_4` - 6 tests total, scattered around the scrap
  cluster in the archive, same "interspersed" pattern as
  `test_multi_step_update` earlier). Proposed a plan before writing any
  code: keep `_1`/`edit_1`/`edit_2`/`_4` (renamed), flagged `test_set_quantity_1`
  and `test_initial_demand_3` as candidates to drop/fold rather than
  deciding unilaterally. User: "Go with your plan, for _1 check if a test
  exist that has quantity in two sub loc and writing on the move, will
  automatically select the quantity at correct place. fold _3 in _4."
  - Checked before dropping `test_set_quantity_1` (writes `move.quantity`
    directly on two bare confirmed, never-reserved moves and just checks
    the write sticks - no real behavior shown): `test_reservation_updates_with_move_quantity`
    (cluster 2) already covers this ground, and far more richly - quantity
    spread across two sub-locations (`shelf_1`/`shelf_2`), several lots,
    and a package, with `move.quantity = X` reassigning reservation across
    all of them correctly as it grows/shrinks. Confirmed redundant - dropped.
  - `test_initial_demand_3` (despite its name, edits `move.quantity`, not
    `product_uom_qty` - the mislabeling flagged in the original proposal)
    folded into `test_initial_demand_4`'s port as a trailing step: after
    proving a delivery's demand increase past available stock needs a
    manual `action_assign()`, the merged test adds `move.quantity = 6`
    and asserts the picking's own `state` is untouched - showing `quantity`
    (the reserved/picked amount) is a different field from `product_uom_qty`
    (the demand) with no effect on the recompute-state mechanism the
    demand field triggers. Confirmed via `stock.move.write()`
    (`stock_move.py` ~866-927): the demand-change special handling
    (unreserve-if-shrinking-below-reserved, `partially_available`
    transition, receipt auto-reassign) is gated entirely on
    `'product_uom_qty' in vals` - a bare `quantity` write never enters that
    branch at all, confirming the fold's premise before writing it.
  Final 4 tests, all appended to `TestMoveReservation` right after
  `test_reservation_updates_with_move_quantity` (new `# ---- Initial
  demand ----` section, before `# ---- Unreserve ----`) - thematically a
  direct continuation of availability/reservation mechanics, not its own
  far-off cluster:
  - `test_new_move_demand_defaults_to_zero_and_survives_product_change`
    (`_1`): a fresh draft move defaults `product_uom_qty` to 0; changing
    the product afterward doesn't reset a demand already set by hand.
  - `test_increasing_reserved_demand_grows_the_move_line_in_place` (`edit_1`):
    growing an already-reserved receipt's demand reassigns automatically,
    the existing line grows in place.
  - `test_decreasing_reserved_demand_shrinks_the_move_line_in_place`
    (`edit_2`): shrinking keeps it fully reserved, the existing line
    shrinks in place rather than being dropped and recreated.
  - `test_increasing_demand_past_available_stock_needs_reassign` (`_3`+`_4`
    merged): growing a delivery's demand past what's currently reserved
    drops to `partially_available` (unlike the unlimited receipt case
    above) - needs a manual `action_assign()`; then the folded-in `_3`
    lesson, writing `quantity` directly afterward leaves the picking's own
    state untouched.
  `test_move_reservation.py` now 1,126 lines, `TestMoveReservation` 49
  tests (45 + 4), file total 55 (49 + `TestMoveReservationMultiStep`'s 6).
  Real DB run, both classes: 49/49 (file), full `/stock` tag: 96/96
  passing, 0 errors. Combined across the four active bucket files
  (`test_move_reservation.py`/`test_warehouse_routing.py`/
  `test_transfer_flow.py`/`test_scrap.py`): **86/86 passing, 0 errors,
  ~9,443 queries, ~10.1s**. `test_move.py` triage progress now 125 of 170
  (74%) - see `00_MASTER_SUMMARY.md`/`test_move.md` for updated counts.
  On review, User asked to relocate and redesign the 4th test: "Move
  `test_increasing_demand_past_available_stock_needs_reassign` in picking
  flow and just check the delivery status base on picking type (duplicate
  the test with all at once, or asap)." Moved it out of
  `TestMoveReservation` (bucket 2, bare-move mechanics) into
  `TestTransferFlow` in `test_transfer_flow.py` (bucket 1, picking-level) -
  it was already checking `delivery.state`/picking status, the same
  "wrong bucket" lesson already applied to scrap and putaway/immediate-
  validate. New `# ---- Shipping policy ----` section there. Split into
  two tests per `stock.picking.move_type` ("Shipping Policy": `'direct'`
  = As soon as possible, `'one'` = All at once), dropping the `_3`-fold
  tail (`move.quantity` write leaving picking state untouched) that this
  refocus superseded - flagging that removal here rather than silently
  dropping previously-verified coverage, same as any other drop in this
  refactor. Confirmed via `stock.picking._compute_state()` +
  `stock.move._get_relevant_state_among_moves()`
  (`stock_picking.py` ~329-376, `stock_move.py` ~1475-1515) before writing
  assertions: a single `partially_available` move reads as `'assigned'`
  on the picking for `move_type='direct'`, but as `'confirmed'` for
  `move_type='one'` - this is exactly what the archived `_4`'s confusing
  `# actually, partially available` comment was dancing around without
  ever testing the alternative. Both new tests set `delivery.move_type`
  explicitly rather than relying on the picking type's own default
  (`res.company.picking_policy`, itself `'direct'`), so the test doesn't
  silently start failing if a fixture default ever changes.
  User's follow-up, same turn: "Also try to increase and decrease the
  move initial demand to check if the delivery state is updated" - added
  a shrink-after-grow step to both. Verified empirically first
  (process point 13's discipline) rather than assumed: shrinking demand
  below what's currently reserved unreserves the excess and drops the
  move to `'confirmed'` - a delivery, unlike a receipt (`receipt_moves_to_reassign`
  in `stock.move.write()`, `stock_move.py` ~888-893), never auto-reassigns
  itself on *any* demand edit, growing or shrinking; a manual
  `action_assign()` is needed either way. Same outcome under both
  shipping policies (a single `'confirmed'` move isn't a `partially_available`
  case, so `move_type` has nothing to disambiguate there). Both tests now:
  confirm/assign at demand 10 (fully reserved) -> grow to 12
  (`partially_available`/`assigned` or `confirmed` per policy) -> reassign
  (`assigned`) -> shrink to 6 (`confirmed` either way) -> reassign
  (`assigned`, quantity 6).
  Also caught and fixed in passing, unrelated to this turn's requests: the
  4th test's `def` line had been silently corrupted to `def c(self):`
  somewhere between sessions (body/docstring intact) - surfaced via the
  harness's own "file changed on disk" notice; moot once the test was
  rewritten from scratch for the move, but flagged to User rather than
  silently absorbed.
  Final: `test_move_reservation.py` 1,097 lines/54 tests (48
  `TestMoveReservation` - the original 45 + 3 of the 4 new initial-demand
  tests, the 4th having moved out - + 6 `TestMoveReservationMultiStep`);
  `test_transfer_flow.py` 258 lines/11 tests (9 + 2 new). Real DB run,
  full `/stock` tag: 97/97 passing, 0 errors. Combined across the four
  active bucket files:
  **87/87 passing, 0 errors, ~9,648 queries, ~10.5s**.

