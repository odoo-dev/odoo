---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 7: mixed lot/serial tracking reservation
tags: lot, serial, tracking, reservation, test_mixed_tracking_reservation
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 702-772; "User" = arm
---

- 7th cluster: **mixed lot/serial tracking reservation**
  (`test_mixed_tracking_reservation_1..9`, interspersed with
  `test_multi_step_update`, in the archive). Before writing anything, read
  all 10 in full and flagged two placement issues, same spirit as
  `test_out_3` earlier: `_3`/`_4` both edit a move's lines *after*
  `_action_done()` - that's a done-move edit, belongs in the upcoming
  `test_edit_done_move_line_1..14` cluster, not here; `test_multi_step_update`
  is unrelated to tracking entirely (a chained-move quantity-propagation
  scenario on a 2-step receipt). User: "Defer _3/_4, move multi_step_update
  now" - deferred the two done-move edits untouched, ported
  `test_multi_step_update` straight into `TestMoveReservationMultiStep` as
  `test_receiving_more_than_demanded_updates_pushed_move_demand` (force a
  receipt through for *more* than its own demand via
  `self._validate_picking(receipt, quantities={receipt.move_ids: 9})`, assert
  the push-generated downstream move's own `product_uom_qty` updates to
  match what was actually delivered, not capped at the original demand) -
  verified via real DB, passed first try.
  For the remaining 7 (`_1`,`_2`,`_5`,`_6`,`_7`,`_8`,`_9`), proposed a merge
  plan before writing any code (same discipline as `link_assign`): `_5` and
  `_6` both show a move line's lot pointing at something with no matching
  quant still validating cleanly from the untracked pool instead of going
  negative - merged into one test, keeping `_6`'s richer double-edit angle
  and dropping `_5`'s narrower manual-move-line-creation variant. User:
  "Go with your plan". Result, all appended to `TestMoveReservation` (plain
  move-level, no picking needed), all confirm→assign via `self._out_move(...,
  validate=False)` + `move._action_confirm()` then manual move-line edits
  (the same idiom as `test_edit_reservation_follows_lot_change` et al.) +
  `self._validate_move(move)` at the end (safe to call even after an
  earlier manual `_action_confirm()` - it just re-runs confirm/assign,
  harmless no-ops at that point, confirmed by this file's own precedent
  pattern):
  - `test_reservation_spans_tracked_and_untracked_quants` (`_1`) /
    `test_reservation_spans_tracked_and_untracked_quants_serial` (`_2`):
    tracked + untracked quants coexist, reserving spans both correctly (2
    lines for lot-tracked, 4 one-unit lines for serial-tracked); `_2` also
    reassigns the untracked lines' lots to brand-new ones before validating,
    still lands clean at 0.
  - `test_reservation_line_lot_reassigned_to_unavailable_lot_still_validates_clean`
    (merges `_5`+`_6`): editing a reserved line's lot - even twice, to lots
    with no matching quant at all - still validates against the untracked
    quant it was actually reserved from.
  - `_7` (same shape as `_1`/`_2` but with quant-creation order reversed) was
    initially ported as a separate test
    (`test_reservation_spans_tracked_and_untracked_quants_tracked_quant_created_first`),
    reasoning it was a genuine order-dependent regression guard, not a
    surface duplicate. User reviewed it and judged it a duplicate of
    `test_reservation_spans_tracked_and_untracked_quants_serial` (`_2`) in
    substance - dropped.
  - `test_unreserve_after_reassigning_to_unavailable_lot` (`_8`): reassign a
    reserved line's lot to one not in stock, then unreserve - restores
    availability cleanly, no error. Initially simplified the archived
    version's strict/non-strict quant-filter assertions down to a single
    aggregate `_check_inventory(..., {self.stock_location: 2})` check after
    unreserve - User asked to make it explicit instead: assert lot1's quant
    is available again right after the lot reassignment (before unreserving,
    via `_check_inventory(..., lot=lot1)`), and after unreserving, assert the
    lot1 quant *and* the untracked quant both still exist and are each
    available (direct `stock.quant._gather()` + `quantity - reserved_quantity`
    checks per quant, since `_check_inventory` without a lot filter only
    gives the combined total for a tracked product, not per-quant presence).
  - `test_reservation_reassigned_lot_goes_negative_without_affecting_other_quants`
    (`_9`): reassigning a line's lot to one with no stock goes negative only
    for that lot - an unrelated large positive quant and an unrelated
    pre-existing negative quant are both left untouched (isolation check,
    not covered elsewhere).
  40 tests total now in `test_move_reservation.py` (34 + 6), 797 lines, 2
  classes. Real DB run, both classes together: 40/40 passing, 0 errors,
  ~4,369 queries, ~4.86s. Reports/dashboard updated to match (`test_move.md`'s
  new "mixed lot/serial tracking reservation" section, placed after
  "reservation across chained moves" chronologically, has the full per-test
  table).
