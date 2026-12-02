---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 21: picking-level misc (group E)
tags: scheduled_date, deadline, date, backorder, cancelled move
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1879-1932; "User" = arm
---

- 21st cluster: **picking-level misc** (group E: `test_scheduled_date_after_backorder`,
  `test_recompute_stock_reference`, `test_internal_picking_uses_shipping_policy_from_picking_type`,
  `test_picking_deadline_excludes_cancelled_move`, `test_move_state_after_split`
  - 5 tests, → `test_transfer_flow.py`). Read all 5 before proposing
  anything. Dropped two as too thin: `test_recompute_stock_reference`
  (`reference` is just a trivial pass-through of `picking.name` for the
  non-inventory case - no real stock-specific logic, barely tests ORM
  recompute) and `test_internal_picking_uses_shipping_policy_from_picking_type`
  (`move_type`'s default-from-picking-type is a one-line compute check
  with no scenario; the already-kept Shipping Policy tests deliberately
  set `move_type` rather than relying on this default, so nothing
  exercises it either way, but this test adds no new behavior). User
  confirmed. Kept 3, new sections in `TestTransferFlow`:
  - `# ---- Scheduling & deadlines ----`:
    `test_picking_scheduled_date_follows_earliest_move_backorder_inherits_the_rest`
    (from `test_scheduled_date_after_backorder`) and
    `test_picking_deadline_excludes_cancelled_move` (1:1).
  - `# ---- Splitting a transfer ----`: `test_move_state_after_split`
    (1:1, dropping the archive's own `productA.is_storable = True` dance
    since `self.product` is already storable by default in `common.py`).

  Real-DB finding on the scheduled-date test: setting a move's `date`
  directly inside a nested `move_ids: [(0, 0, {...})]` creation command
  (as the archive did via `Form`, and as my first port did via
  `_create_picking`'s dict-form `moves` entries) silently gets lost - the
  move ends up with `date` = `fields.Datetime.now()` regardless of what
  was in the dict, even though the move stays in `draft` (so this isn't
  `_action_confirm()`/`_autoconfirm_picking()` touching it either -
  confirmed `_autoconfirm_picking()`'s own filter,
  `move.state == 'draft' and move.quantity`, never matches a freshly
  created move with no reservation yet). Isolated via a throwaway probe
  test (added temporarily to `tests/__init__.py`, removed after): a bare
  `stock.move.create({..., 'date': X})` - whether standalone or via an
  explicit `picking_id` FK pointing at an *already-existing* picking -
  keeps the explicit date correctly; only the nested-o2m-inside-
  `picking.create()` path loses it. Didn't fully root-cause *why* inside
  the ORM (deep enough to be a framework-level quirk unrelated to stock's
  own business logic, and the field itself - `stock.move.date` - has no
  compute/inverse that could explain it); the practical, reliable fix
  instead: build the picking via `_create_picking()` without `date` in
  the per-move dicts, then **write** each move's `date` afterward
  (`move_product.date = ...`) - confirmed via the same probe that a
  plain write always sticks. **Lesson for future tests**: don't set a
  move's `date` (or possibly other plain, non-precompute fields) inside
  a nested `move_ids` create command - write it on the move after
  creation instead.
  User, same turn: "You can delete `test_picking_deadline_excludes_cancelled_move`
  since we can't have cancelled move in the picking anymore" - deleted
  outright, no replacement (same spirit as the move-line-aggregation
  cluster's earlier cancel-move drop - a scenario the current model no
  longer allows). Final: 5 archived → 2 kept (not 3 - see above), 3
  dropped, 0 merges. `test_transfer_flow.py` now 359 lines, 14 tests.
  Real DB run: 14/14 passing, 0 errors.

