---
who: arm
when: 2026-11 (undated)
scope: archive/test_stock_return_picking.py triaged solo; package partial return; owner instead of partner
tags: returns, exchange, action_exchange, owner, partner, consignment, package, _check_entire_pack, result_package_id
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 3088-3204; "User" = arm
---

- User committed all of the above (`git log` shows a fresh
  `891d5c7d46c4 [REF] stock: reorganize tests by feature area`), then
  asked to triage a THIRD archived file end to end, full autonomy this
  time ("Do the full file and I will check the reporting to review it" -
  no per-cluster back-and-forth like the original `test_move.py`/
  `test_move2.py` process). No file was named, so picked one myself:
  `archive/test_stock_return_picking.py` (9 tests, 359 lines) - a clean
  fit for the already-built "Returns" territory in `test_transfer_flow.py`
  /`TestTransferFlowMultiStep`, and low risk given the test_move-vs-
  test_transfer_flow dividing line was just sharpened a few entries
  above. Went through all 9:
  - `test_stock_return_picking_line_creation` + `test_return_picking_with_different_uom`
    → **merged** into one new test,
    `test_return_preserves_each_moves_own_uom` (two moves of the same
    product, different UoMs including a non-default one, one return line
    per move each keeping its own UoM) - same underlying lesson tested
    from two angles in the archive, no reason to keep as two tests.
    Used `self.uom_pack_6` for the second UoM (not "dozen" - already the
    house convention elsewhere in this file, `uom.product_uom_dozen`
    ships inactive).
  - `test_return_picking_SN_pack` → its only non-trivial, not-yet-covered
    assertion ("a return never copies the original picking's own
    assigned `user_id`") **folded** into the existing
    `test_return_to_a_different_location_than_the_original_source` as
    one extra assertion - the serial/pack-in-a-box mechanics around it
    weren't actually asserted on in the archive, so nothing lost by not
    porting them.
  - `test_return_location` → **dropped**, redundant: the same
    "unqualified return defaults to the original source location"
    premise is already implicit in
    `test_return_to_a_different_location_than_the_original_source`'s own
    first (`return_to_source`) branch.
  - `test_return_incoming_picking` → **kept**, renamed
    `test_return_of_a_receipt_carries_over_its_partner` - partner
    carry-over to a return wasn't tested anywhere yet.
  - `test_stock_return_for_exchange` + `test_product_quantities_in_return_for_exchange`
    → **kept**, split into two focused new tests rather than one long one
    (the archive bundled lifecycle/structure checks and forecast/on-hand
    quantity checks into a single sprawling test):
    `test_exchange_creates_a_linked_replacement_receipt` (the exchange
    picking is a real new receipt, explicitly unlinked from the original
    move chain - `move_orig_ids`/`origin_returned_move_id` both cleared)
    and `test_exchange_restores_the_returned_quantity_once_received`
    (on-hand drops when the return ships, forecast never does since the
    exchange is already expected; on-hand catches back up once the
    exchange itself is received). `action_exchange()` - a whole feature
    area (return + a simultaneous independent replacement receipt) - had
    zero coverage anywhere in the new suite before this.
  - `test_return_pick_after_returning_partial_delivery` → **kept**, moved
    into `TestTransferFlowMultiStep` (needs the real pick→ship chain,
    not a bare delivery) as
    `test_returning_the_picks_own_remainder_sources_from_output`,
    rewritten onto current helpers (`_create_picking`/`_validate_picking`,
    not the archive's own `self.warehouse_1`/raw `self.PickingObj.create`).

  Net: 5 new test methods, 1 existing test extended by one assertion, 2
  archived tests merged into 1 new one, 1 dropped as redundant. Deleted
  `archive/test_stock_return_picking.py` per the archive folder's own
  stated convention (delete once triaged). Verified: all 6
  new/changed tests pass in isolation; full `/stock` tag **175/175
  passing, 0 errors** (up from 170).

  Noted in passing, not acted on: `archive/test_move.py` (7131 lines)
  is still sitting in the archive folder despite `test_move.md` itself
  declaring its triage "fully complete" - should have been deleted per
  the same convention; left alone since it's unrelated to this task and
  wasn't asked for.

- **New gap found by User asking "do we have a test that sends a pack,
  checks it's in the customer quant, then returns from it without
  returning the pack itself?"** - no, nowhere (archive or new suite).
  Added `test_returning_part_of_a_delivered_package_leaves_it_with_the_customer`
  to `TestTransferFlow`'s "Returns" section. Key mechanic, worth
  remembering: `result_package_id` is **never** copied from the reserved
  quant's own `package_id` by `_prepare_move_line_vals()` - reservation
  only ever sets the move line's *source* `package_id`. What actually
  keeps the package attached is `stock.picking._check_entire_pack()`
  (called automatically at the end of every `_action_assign()`, unless
  `bypass_entire_pack` is in context): if a move line's reservation
  happens to consume a package's *entire* remaining content, it
  auto-stamps `result_package_id = package` (and `is_entire_pack =
  True`); a *partial* draw from the same package does not, so the
  product lands as loose stock while the (lighter) package stays put.
  So: deliver the whole 10-unit package → auto-entire-pack → quant at
  customer still carries `package_id`. Return only 4 of those 10 →
  not-entire → return's own move line reservation naturally comes back
  with `result_package_id` empty already, no manual
  `move_line_ids.result_package_id = False` needed (User caught this:
  "do you really need to set result_package_id to False? It's not
  automatic?" - correct, it's already the default, asserting `assertFalse`
  on it is enough).
- **`test_return_of_a_receipt_carries_over_its_partner` renamed to
  `test_return_of_a_receipt_carries_over_its_owner`, per User correction.**
  `stock.picking`/`stock.move` have a `partner_id` ("Contact" - the
  vendor/customer on the transfer) *and*, separately, `owner_id`
  ("Assign Owner" - consignment: goods held but not owned by the
  company). The archived original literally tested `partner_id`
  carryover to a return, but conceptually that's not "the consignment
  feature" at all - `owner_id` is. User: "When we set a partner on quant
  and move, we should use terminology owner instead of partner since it
  tests the consignment feature." Rewrote the test around `owner_id`
  instead (receipt with `owner_id=owner.id` → validate → return →
  `return_picking.move_line_ids.owner_id == owner`, carried through
  because reservation off the now-owned quant at `stock_location`
  naturally copies the quant's own `owner_id`, same mechanism as lot/package
  carry-through) - kept the unrelated `reference` assertions as-is, they
  were never about partner/owner. Mirrors the existing, correctly-named
  `test_receive_with_owner_carries_owner_to_quant` in `test_move.py`.
  Verified: both changes pass in isolation and the full `/stock` tag is
  **176/176 passing, 0 errors** (up from 175).
- User, right after: "You can delete test_returning_the_picks_own_remainder_sources_from_output,
  not interesting" - removed it from `TestTransferFlowMultiStep` (back
  to 4 tests). Full `/stock` tag re-verified: **175/175 passing, 0
  errors**. Lesson: a test ported during a solo full-file triage and
  verified passing can still get cut later once User actually reviews
  it - "verified passing" was never the bar for "worth keeping", just
  for "doesn't lie if kept".
