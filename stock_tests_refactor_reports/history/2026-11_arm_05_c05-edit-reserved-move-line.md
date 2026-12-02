---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 5: edit a reserved move line (test_edit_reserved_move_line_1..9)
tags: reservation, edit move line, lot, package, owner, location, negative
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 585-604; "User" = arm
---

- 5th cluster: **edit a reserved move line** (`test_edit_reserved_move_line_1..9`
  in the archive) - editing a reserved move line's location/lot/package/owner
  directly re-targets the reservation. Pruned the 4 parallel field-variation
  tests (`_1`-`_4`: location/lot/package/owner, all the same mechanic) down
  to 2 (location, lot - `test_edit_reservation_follows_location_change`/
  `test_edit_reservation_follows_lot_change`), dropping package/owner as
  redundant repeats. Also pruned `_7`/`_8` (same lesson - lot assigned after
  reservation doesn't change quantity/go negative - at two complexity levels)
  down to 1, keeping the simpler `_7` (`test_edit_reservation_assigning_lot_afterwards_keeps_quantity`)
  over the more complex mixed-lines `_8`. Kept `_5` (combined lot+package
  edit), `_6` (editing to a location with *no* stock forces negative, not
  blocked), `_9` (no cap on manually-written move-line quantity) as-is - each
  tests something genuinely distinct. 9 archived -> 6 new tests, 3 dropped,
  0 merges. `shelf_1`/`shelf_2` created locally per test via
  `_create_location()` (not shared fixtures), same pattern as
  `test_reservation_updates_with_move_quantity`. 29 tests total now in
  `test_move_reservation.py`, all reconfirmed via real DB
  (29/29, ~2,551 queries, ~2.9s). Reports/dashboard updated to match (see
  `test_move.md`'s new "edit a reserved move line" section for the full
  per-test table).
