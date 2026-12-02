---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 19: show_* computed fields (group C)
tags: show_operations, computed fields, test_compute_show_info
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1797-1814; "User" = arm
---

- 19th cluster: **show_* computed fields** (group C: `test_compute_show_info`,
  `test_show_quant_create_lots_only` - 2 tests). Read `stock.move._compute_show_info()`
  (`stock_move.py` ~782-794) before writing anything, since the two
  archived tests only exercise one combo each and I wanted the merged
  test to cover the formula's actual branches, not just restate the two
  archived scenarios. Merged into
  `test_show_quant_and_lot_fields_depend_on_picking_type_lot_settings`
  (`TestMoveReservation`, new `# ---- Lot/quant display fields ----`
  section right after "Basic in/out lifecycle"): 3 moves -
  incoming+lot-tracked with both `use_create_lots`/`use_existing_lots`
  True (archive's `_1`), outgoing+untracked with create-lots-only
  (archive's `_2`'s untracked half), outgoing+lot-tracked with
  create-lots-only (archive's `_2`'s tracked half, but also newly
  asserting `show_lots_text`/`show_lots_m2o` there, not just `show_quant`
  as the archive did). Real-DB finding: writing `use_create_lots`/
  `use_existing_lots` directly on `self.picking_type_in`/`_out` needs
  `with_user(self.user_stock_manager)` - the class's default `stock_user`
  can't write `stock.picking.type`. 2 archived → 1 new test, 0 drops.
