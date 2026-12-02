---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 23: free_reservation tie-break, re-derived (group G)
tags: _free_reservation, unreserve order, scheduled furthest in the future, scrap
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1961-2003; "User" = arm
---

- 23rd cluster: **free_reservation tie-break, re-derived** (group G:
  `test_free_reservation` - 1 test). First port
  (`test_free_reservation_unreserves_the_latest_move_when_tied`, bare-move
  level in `test_move_reservation.py`'s Unreserve section, ported close
  to 1:1 from the archive including `freeze_time` to force two same-date
  moves) verified passing, but User judged it "an edge case" and asked
  for something more interesting instead: "it would be more interesting
  to check that the picking with last scheduled date is unreserved...
  adapt the test in transfer flow instead." Deleted the first version
  (and its now-unused `freezegun`/`Datetime` imports) and read the real
  mechanism before writing the replacement:
  `stock.move.line._get_outdated_candidate_sort_key()`
  (`stock_move_line.py` ~853-859) sorts unreservation candidates by
  "same picking as the triggering line first, then latest
  `scheduled_date` first" - so the PRIMARY rule (not just a same-date
  tiebreaker) is "the picking scheduled furthest in the future gives up
  its reservation first." New test,
  `test_scrap_unreserves_the_picking_scheduled_furthest_in_the_future`,
  in `test_transfer_flow.py`'s new `# ---- Reservation priority across
  pickings ----` section: two deliveries for the same product with
  different scheduled dates (2 vs. 5 days out), both fully reserved;
  scrapping enough to make stock insufficient for both leaves the
  earlier-scheduled delivery untouched and partially unreserves the
  later one.
  Two real-DB findings while writing it: (1) confirmed via a throwaway
  probe (temporarily added to `tests/__init__.py`, removed after) that
  `_free_reservation` only triggers from inside `_action_done()`'s own
  move-line-validation loop (`stock_move_line.py` ~710-720, when
  consuming stock makes a location's available quantity go negative) -
  not from any direct quant-quantity write - so the scrap has to be
  validated (`self._scrap()`, not just created) for this to fire at all,
  which it already was; (2) the actual reservation WAS correctly stolen
  from the later delivery (confirmed via its `move_ids.quantity` dropping
  from 3 to 1), but asserting on `late_delivery.state` (the *picking's*
  state) read as `'assigned'` regardless, because a single
  `partially_available` move reads as its picking's own `'assigned'`
  under the default `move_type='direct'` (ASAP) policy - the exact same
  fact already documented from the initial-demand cluster earlier in
  this refactor. Fixed by asserting on `late_delivery.move_ids.state`
  directly instead of the picking's own `state`, since that's genuinely
  what the lesson is about. `test_transfer_flow.py` now 383 lines, 15
  tests. Real DB run: 15/15 passing, 0 errors.

