---
who: arm
when: 2026-11 (undated)
scope: follow-up: real MTO via procurement (_sell/_create_procurement) and the all-pull "rigid process" class TestStockMoveMultiStepPull
tags: MTO, _sell, _create_procurement, route_warehouse0_mto, inactive route, test_old_rules, all-pull, TestStockMoveMultiStepPull, test_mto_to_mts, procure_method
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2407-2531; "User" = arm
---

- Follow-up to the `test_move2.py` triage's `TestPickShip` MTO cluster
  (`test_mto_to_mts`/`_2`/`_3`, `test_mto_moves_transfer`, `test_mto_cancel_move_line`
  - all dropped as unreproducible hand-wired premises, see above). User's
  push-back: those premises were wrong, but the *mechanic worth protecting*
  - a sale-like need triggering a real MTO pull chain - still deserved a
  test, built the *right* way: via `stock.rule.run()`, the way another
  module (e.g. `sale_stock`) actually creates a need, not a hand-wired move.
  Added two `common.py` helpers for this: `_create_procurement(product,
  location, quantity, **values)` (wraps `stock.rule.Procurement` +
  `stock.rule.run()`, defaulting `values['warehouse_id']` to `self.warehouse`
  - mirrors `sale_order_line._create_procurements()`'s own call shape) and
  `_sell(product, quantity, **values)` (alias defaulting the need's location
  to `self.customer_location` - what a confirmed sale order line's own
  procurement looks like). Added
  `test_sale_need_on_mto_resupplied_product_pulls_a_linked_receipt` in
  `test_warehouse_routing.py`'s `TestWarehouseRouting` (right after the
  existing `test_replenish_wizard_resupplies_from_another_warehouse`, same
  2-warehouse-resupply fixture pattern): product on `route_warehouse0_mto` +
  a resupply-from-another-warehouse route, `self._sell()` for a quantity
  with no stock in `self.warehouse` - this pulls a *real* 3-move chain (the
  other warehouse's own delivery → this warehouse's receipt → the original
  delivery), validated end to end, ending with the original delivery
  actually `assigned`. Real-DB gotcha hit along the way:
  `stock.route_warehouse0_mto` ships with `active=False` - reading
  `product.route_ids` back after writing an inactive route onto it silently
  drops it (the ORM filters inactive related records on read, context
  `active_test` and all), even though the m2m write itself succeeds at the
  DB level - so `_get_rule()` fell through to the warehouse's own default
  MTS pull rule instead, and the delivery came back `make_to_stock`. Caught
  via a throwaway debug `AssertionError` printing `rule_id`/`route_id`
  (removed once understood) rather than guessing. Fixed by explicitly
  setting `route_mto.active = True` first - the same thing checking a
  product's "MTO" checkbox for the first time does for real, since the
  route is shared/global rather than per-product. Verified: isolated test
  0 failed, full `/stock` tag 158/158 (up from 157).

- Double-checked the dropped `test_move2.py` MTO cluster
  (`test_mto_to_mts`/`_2`/`_3`, `test_mto_moves_transfer`,
  `test_mto_cancel_move_line`) against this new routing knowledge, per
  User's ask - **first pass concluded "nothing to correct", which was
  wrong, corrected in a second pass below once User pointed at
  `archive/test_old_rules.py`.** First pass read `_get_rule_values()`/
  `_generate_global_route_rules_values()` and concluded: for
  `pick_ship`/`pick_pack_ship`, only the *first* hop (Stock → Customer,
  `pick_type`, `pull`) is ever independently procured - every later hop is
  `action='push'`, fired off the previous hop's own `_action_done()`, never
  through a procurement of its own - so "ship" never has an
  independently-resolved `procure_method` to transition away from. **True
  only for the *default* delivery-steps config.** Also noted along the way
  (still correct, keep this part): a pull rule's own `location_dest_id`
  (e.g. the pick rule's, literally `customer_loc`) is **not** what the
  created move's actual `location_dest_id` ends up being unless
  `rule.location_dest_from_rule` is set - it only drives
  `forecasted_location_id` and future rule-lookup keying; the move's real
  destination still comes from its own `picking_type_id`'s default, which
  is why the pick move correctly still goes to Output, not straight to the
  customer.

  User: "we have also a different behavior that users do... a rigid
  process and need a strong planning. They do create pick → pack → ship in
  push but all of them in pull. You can check the test_old_rules file."
  Reading `archive/test_old_rules.py`'s `setUpClass` (kept specifically
  because "the old rules are still a valid setup for multi-step routes")
  revealed the missing piece: rewriting a warehouse's delivery route so
  every step *after* the first is also `action='pull'` makes each step
  genuinely independently procured and chained by a real
  `move_orig_ids`/`move_dest_ids` link, generated **upfront, all at once**
  - exactly the archived tests' premise, just built via real rule
  configuration instead of hand-wiring. The one extra piece `test_old_rules.py`
  does that isn't obvious from the action flip alone: every rule in a
  route's own `location_dest_id` field stores the *route's ultimate
  destination* (the customer), not its own immediate next hop - so without
  also narrowing each rule-but-the-last's `location_dest_id` to the next
  rule's own `location_src_id`, every later hop collides with the first at
  the same (customer, route) key and `_get_rule()` only ever resolves the
  lowest-sequence one, so nothing downstream gets created at all (confirmed
  empirically first via a throwaway probe `test_probe_old_rules.py`, added
  to `tests/__init__.py` temporarily, before touching real test files).

  With that fixed, re-probed all 5 dropped tests against a real,
  all-pull-rewritten `pick_ship` warehouse (via `env['stock.rule'].run()`,
  not hand-wiring) - **4 of 5 reproduce exactly as the archived tests
  claimed**: cancelling the pick reverts the ship to `make_to_stock`
  (`test_mto_to_mts_2`'s mechanic - confirmed via `stock_move.py`'s
  `_action_cancel()`, the non-`propagate_cancel` branch explicitly resets
  `move_dest_ids`' `procure_method`); moving either end of the link (the
  pick's own destination, *or* the ship's own source) before validating
  breaks it the same way (`test_mto_to_mts`/`_3` - confirmed via
  `stock_move.write()`'s `move_to_check_location` handling); and once
  unblocked, the ship reserves exactly what the pick delivered, not
  whatever else was already sitting at the same output location
  (`test_mto_moves_transfer` - the fork's original "falsified empirically"
  finding was apparently against the wrong, push-based setup). Ported all 4
  as a **new class**, `TestStockMoveMultiStepPull` in `test_move.py`
  (sibling to `TestStockMoveMultiStep`, same "reservation across a real
  chained delivery" territory, just the all-pull "rigid process" variant of
  it) - User's explicit call, after an earlier draft used a reusable
  `common.py` helper (`_make_delivery_fully_pull(warehouse)`) called per
  test against a few freshly-created throwaway warehouses instead: "Instead
  of using a method `_make_delivery_fully_pull` use a new class with a
  specific setup `TestStockMoveMultiStepPull`." Removed that helper
  entirely and moved the rewrite into this class's own `setUpClass` instead
  (against the shared `cls.warehouse`, same pattern `TestStockMoveMultiStep`
  itself already uses) - one shared, already-configured warehouse per test
  method, not a fresh one each time. 5th test added beyond the 4 revived
  ones: `test_mto_moves`, making the "both pick and ship exist right away,
  already linked" premise itself explicit before the other 4 build on it.
  Kept the original archived names (`test_mto_moves`, `test_mto_to_mts`/`_2`/
  `_3`, `test_mto_moves_transfer`) rather than the longer descriptive names
  used in an earlier draft - User's call: "I like the fact to directly see
  the targeted flow" in the name itself, with the specifics (what triggers
  the MTS revert, what's being asserted) moved into the docstring instead.

  The 5th archived test, `test_mto_cancel_move_line`, also reproduces
  (confirmed via probe: partial pick delivery → backorder → ship correctly
  reads `partially_available` with a 5-unit line) but wasn't ported - its
  real lesson (move-state recompute reacting to `move_orig_ids`'
  completion/backorder status) is a `_recompute_state()` nuance that isn't
  actually specific to the pull-chain vs. push distinction this follow-up
  is about; left as a candidate for a separate pass rather than stretching
  this one's scope.

  Verified: isolated `TestStockMoveMultiStepPull` 5/5, full `/stock` tag
  163/163 (up from 158).

