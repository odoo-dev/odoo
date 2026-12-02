---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 13: in-date / removal strategy (test_in_date_1..3)
tags: in_date, FIFO, removal strategy, _gather strict, tracked
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1311-1366; "User" = arm
---

- 13th cluster: **in-date / removal strategy** (`test_in_date_1..3` - 3 tests,
  immediately following the initial-demand cluster's territory in the
  archive). Checked for overlap before writing anything: `test_edit_done_move_line_follows_lot_change`
  (edit-done-move-line cluster) already covers the same *mechanism* as
  `_2` (editing a done line's lot re-syncs quants) but never checks
  `in_date` - confirmed `_2`'s unique value is specifically the
  in_date-preservation angle, not a duplicate. No existing removal-strategy
  test anywhere in the new structure, and no `pack_location` fixture in
  `common.py` - used a local `self._create_location('Pack')` per test
  instead (one-off destination, not a shared fixture - same judgment as
  `destination = self._create_location('Destination')` elsewhere in this
  file). Proposed keeping all 3 (not a redundant-variant cluster like
  earlier ones - each shows a genuinely distinct mechanism): `_1` (plain
  in_date propagation across an internal move, the simple baseline), `_2`
  (FIFO removal strategy picks the oldest lot by default + editing the
  resulting done line's lot afterward swaps both quants' in_dates
  correctly), `_3` (creating a brand-new move line directly on an
  already-done move - as opposed to editing an existing one - also carries
  the lot's own in_date correctly). All 3 ported 1:1, renamed descriptively,
  appended as a new `# ---- In-date / removal strategy ----` section in
  `TestMoveReservation`, right before `# ---- Mixed lot/serial tracking
  reservation ----` (thematically close to the done-move-line-editing
  section just above it).
  Real-DB finding (2 of 3 failed on first run): `stock.quant._gather(...,
  strict=True)` with no `lot_id` passed doesn't mean "any lot" - its
  domain (`_get_gather_domain`, `stock_quant.py` ~793-812) becomes
  `lot_id in [False]` when `strict=True` and `lot_id` is falsy, which
  **excludes every lot-tracked quant** and matches only the untracked
  pool. The existing scrap-cluster precedent for this pattern
  (`_gather(self.product, self.stock_location, strict=True)` in
  `test_scrap_move_back_to_stock_restores_quant_cleanly`) only worked
  because that product is untracked - copying the same shape for a
  lot-tracked product silently returns an empty recordset instead of
  raising, so `quant.in_date` read back `False` and tripped `assertTrue`,
  not an obvious "wrong domain" error. Fixed by always passing the actual
  `lot_id` to `_gather()` once a product is lot/serial-tracked, never
  relying on `strict=True` alone to mean "the one relevant quant" for a
  tracked product. **Lesson for future tests**: `_gather(product,
  location, strict=True)` with no `lot_id` is only safe for an untracked
  product; for a tracked one, capture the lot (e.g.
  `move.move_line_ids.lot_id` right after `_in_move(..., lot_names=[...])`)
  and pass it explicitly.
  Also fixed in passing: `TestMoveReservation`'s class docstring still
  said "putaway, reservation, removal strategy, scrap, UoM conversion,
  editing a done move" - stale on two counts (putaway moved to
  `test_warehouse_routing.py`, scrap to its own file, long before this
  cluster) and now finally true on "removal strategy" since this cluster
  actually added one. Rewritten to "reservation, removal strategy, UoM
  conversion, editing a reserved or a done move".
  3 new tests, `test_move_reservation.py` now 1,185 lines, 57 tests total
  (`TestMoveReservation` 51 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, both classes together: 51/51 (`TestMoveReservation`, file-level
  tag), full `/stock` tag: 100/100 passing, 0 errors. Combined across the
  four active bucket files: **90/90 passing, 0 errors, ~10,094 queries,
  ~13.3s**. `test_move.py` triage progress now 128 of 170 (75%).

