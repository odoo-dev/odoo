---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 6: reservation across chained moves (test_link_assign_1..10)
tags: move_orig_ids, move_dest_ids, hand-wiring, pick_ship, push, TestStockMoveMultiStep, backorder, merge
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 605-701; "User" = arm
---

- 6th cluster: **reservation across chained moves** (`test_link_assign_1..10`
  in the archive). User asked "would it be possible to merge some of those
  tests?" before writing anything - proposed keeping 6 of 10 (`_1`, `_2`,
  `_3`, `_5`, `_6`, `_10`), dropping `_4` (lot variant of `_3`, redundant),
  `_7`/`_8`/`_9` (UoM-rounding+backorder+MTO combos, narrow combinations of
  mechanics covered elsewhere) - User: "Keep with the plan". First
  implementation attempt and its failure, and the full redesign User asked
  for, are covered in process point 13 above (don't repeat that mistake).
  Final result, all in a new class `TestMoveReservationMultiStep(TestStockCommon)`
  appended to `test_move_reservation.py`, `_test_user_groups =
  ('stock.group_stock_user',)` (needed for `stock.lot` creation - initially
  missed, caught by a real-DB `AccessError` on the lot test, same lesson as
  every other access-rights gap in this file: verify, don't assume):
  - `setUpClass`: `cls.warehouse.with_user(cls.user_stock_manager).write({'delivery_steps':
    'pick_ship'})`, then `cls.picking_type_pick = cls.warehouse.pick_type_id`,
    `cls.output_location = cls.warehouse.wh_output_stock_loc_id`.
  - `test_validating_pick_creates_and_reserves_ship` (`_1`): create only the
    pick (`self._create_picking(self.picking_type_pick, moves=[(self.product, 1)])`),
    `self._validate_picking(pick)`, then `ship = pick.move_ids.move_dest_ids.picking_id`
    - the push rule created and reserved it, nothing hand-wired.
  - `test_validating_pick_creates_and_reserves_ship_lot` (`_2`): same, lot
    carries through automatically.
  - `test_backorder_pick_without_reference_pushes_its_own_ship` /
    `test_backorder_pick_merges_into_existing_ship` (re-derives `_3` and
    `_6` together, merged, as two tests instead of one): a pick that can
    only partially deliver (1 of 2 units in stock) creates a backorder pick
    for the rest via the normal `button_validate()` →
    `_process_backorder_wizard()` flow. First built as a single test
    asserting **each pick pushes its own separate ship picking** - verified
    empirically with a throwaway exploratory test (`print()`s of
    picking/move state after each step, since the archived version's "2
    sources merge into 1 destination" framing doesn't actually happen
    through real push routing with no procurement group behind it). User
    pushed back ("it should merge in the previous ship. It looks a real
    bug") - traced the real mechanism by reading
    `stock.move._assign_picking()`/`_search_picking_for_assignation()`/
    `_search_picking_for_assignation_domain()` (`stock_move.py` ~1593-1656)
    and `stock.rule._push_prepare_move_copy_values()`: **not a bug** - the
    merge is gated entirely on `reference_ids` (a `stock.reference`,
    normally populated by a sale order via `sale_stock`), not on picking
    state (`'assigned'` is in fact an eligible state per the domain). A
    plain `_create_picking()` call with no sale order behind it never gets
    a `reference_ids`, so the merge path is simply never reached - nothing
    to do with push being "broken". Confirmed both ways empirically
    (another throwaway exploratory test, this time creating a
    `stock.reference` directly via `self.env['stock.reference'].create(...)`
    - this model lives in `stock` itself, no `sale_stock` dependency needed
    - and linking it via `reference_ids` on the pick's move dict). With the
    reference, the backorder's push merges into the same ship picking, and
    the two pushed moves themselves merge into one, now fully reserved.
    User's final call: keep **both** as separate tests rather than picking
    one, so both real outcomes are explicit in the suite rather than one
    being an unstated assumption.
  - `test_ship_reservation_reduced_by_prior_shortage` (re-derives `_10`,
    renamed from the original `test_pushed_ship_accounts_for_prior_negative_quant_at_output`
    - User's feedback: "too complex we don't understand at first sight"):
    force an unrelated ship through with zero stock at the output location
    first (`self._validate_picking(forced_ship, quantities={forced_ship.move_ids: 1})`
    - needed because plain `button_validate()` refuses a zero-quantity
    transfer outright, this is how to force one through a picking rather
    than a bare move), leaving a -1 quant there; then a pick that fully
    satisfies its own 2-unit demand still only pushes a *partially_available*
    ship (1 of 2), since the output location's net quantity is reduced by
    the pre-existing negative quant - matches the archived test's point
    once re-derived through a real picking instead of manual moves.
  - `test_link_assign_5` (1 source → 2 destinations, fan-out): first
    dropped outright reasoning a single pushed move can't fan out via a
    real push rule - User then asked to investigate a specific alternative
    before accepting the drop: 2-step reception (`reception_steps =
    'two_steps'`) + an orderpoint per shelf (`shelf_1`/`shelf_2`), reasoning
    this would be a *pull* flow (supplier→input, then input→shelf_1 and
    input→shelf_2) rather than push, so might fan out naturally.
    Investigated by reading `stock.warehouse.get_rules_dict()`
    (`stock_warehouse.py` ~773-798) and `stock.rule._get_stock_move_values()`
    (`stock_rule.py` ~298-363), confirmed empirically with a throwaway
    exploratory test: 2-step reception's rules are (1) a **pull**,
    Supplier→`WH/Stock` directly (not Input - the Routing tuple's
    `location_dest_id` *is* `lot_stock_id`), and (2) a **push**, Input→Stock.
    An orderpoint at a sub-location walks up and matches rule (1), but
    `_get_stock_move_values` only sets the move's `location_dest_id` from
    the rule when `location_dest_from_rule` is true - here it isn't, so the
    move's destination falls back to its own compute
    (`picking_id.location_dest_id`, i.e. the picking type's generic
    default, `Input`) - **not** the orderpoint's shelf. Two orderpoints at
    two different shelves produced exactly **one** receipt (Supplier→Input,
    two unmerged move lines) and **zero** `Input→shelf` moves - no fan-out
    at all, confirming there's no accessible real-routing equivalent within
    reasonable complexity (would need custom per-shelf pull rules or
    putaway rules, neither "just configure + use real flow"). User: "drop
    it for now" - dropped, this investigation written up so it isn't
    silently re-attempted later.
  34 tests total now in `test_move_reservation.py` (29 + 5), 680 lines, 2
  classes. Real DB run, both classes together: 34/34 passing, 0 errors,
  ~3,783 queries, ~4.2s. Reports/dashboard updated to match (`test_move.md`'s
  new "reservation across chained moves" section has the full per-test
  table including the abandoned-approach writeup and the `reference_ids`
  finding).
