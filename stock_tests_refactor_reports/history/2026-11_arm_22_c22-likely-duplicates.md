---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 22: likely duplicates vs. existing coverage (group F)
tags: duplicates, drop
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1933-1960; "User" = arm
---

- 22nd cluster: **likely duplicates vs. existing coverage** (group F:
  `test_storage_category_restriction`, `test_correct_quantity_autofilled`
  - 2 tests). Compared both directly against the tests they were
  suspected of duplicating before writing anything:
  `test_storage_category_restriction` confirmed as a straight duplicate
  of the already-kept `test_putaway_storage_category_quantity_capacity_blocks_once_full`
  (same lesson - a quantity-capacity storage category caps a putaway
  destination, falls back to the generic location once full - and the
  kept test's per-move location assertions are already more precise than
  the archived test's `total_qty <= capacity` check) - dropped outright.
  `test_correct_quantity_autofilled` is only a *partial* duplicate: its
  first half (creating one line via `quant_id` auto-fills the move's
  full demand) duplicates the already-kept
  `test_create_line_from_quant_in_different_uom`, but its second half
  (creating a *second* line via `quant_id` after the first line's
  quantity was shrunk - the second line auto-fills only the remaining
  demand, not the full demand again) is genuinely new, nothing else
  covers it. User confirmed re-deriving a narrower test for just that
  second half rather than porting the whole thing. Result:
  `test_creating_a_second_line_from_quant_id_only_fills_remaining_demand`,
  appended to `TestMoveReservation`'s UoM-conversion section right after
  `test_create_line_from_quant_in_different_uom` (thematically adjacent -
  both about creating a line via `quant_id`), dropping the archive's
  first-half assertion and its `uom_dozen`-era framing. 2 archived → 1
  new test, 1 dropped outright. `test_move_reservation.py` now 1,397
  lines, 66 tests (`TestMoveReservation` 60 + `TestMoveReservationMultiStep`'s
  6). Real DB run, file tag: 60/60 passing, 0 errors.

