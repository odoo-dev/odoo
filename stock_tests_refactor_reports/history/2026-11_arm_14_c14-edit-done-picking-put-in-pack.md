---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 14: editing a done picking / put in pack
tags: put in pack, done picking, package, test_change_product_type, picked-first
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1367-1440; "User" = arm
---

- 14th cluster: **editing a done picking / put in pack** (`test_change_product_type`,
  `test_edit_done_picking_1`, `test_put_in_pack_1..3` - 5 tests, right
  after the in-date cluster's territory in the archive). Read all 5 in
  full before proposing anything.
  - **Flagged, User didn't object so dropped**: `test_change_product_type`
    - its own docstring claims changing a product's type/tracking "will
    raise a user error" in several scenarios, but the test code never
    calls `assertRaises` anywhere. Checked `product.template.write()`
    (`product.py` ~1100-1128) to see whether the current model even
    enforces this: it doesn't - changing `is_storable` with existing
    moves/quantities silently calls `_clean_reservations()`/
    `_reset_inventory()` instead of raising. Neither the test's own code
    nor the current model backs up the docstring's claim - dropped rather
    than porting a test whose premise is false.
  - `test_edit_done_picking_1` + User's instruction ("keep the test that
    adding a stock.move.line in a picking will create the stock.move (in
    done and not done state - single test)"): the archive only covered
    the done-picking half (`stock.move.line.create()` with `picking_id`
    but no `move_id` auto-generates a `stock.move`). Extended into one
    test covering both halves - confirmed by reading
    `stock.move.line.create()` (`stock_move_line.py` ~357-399) that the
    two halves are genuinely different code paths: for a **not-done**
    picking, a new line first tries `_get_linkable_moves()` (matches by
    `product_id` within the picking) and only creates a fresh move if
    nothing matches - so the not-done half needs a product with no
    existing move in the picking to actually exercise move-creation
    rather than linking; for a **done** picking, `create_move()` is
    called unconditionally, no linkable-move check at all - even a
    product that already has a move on this picking still gets a brand
    new one. Test does both: a not-done delivery with one move for
    `self.product`, add a line for a different product (no existing move
    to link, forces creation) - then validates to done - then adds
    another line, this time for `self.product` itself (which already has
    a done move here), confirming the done-half never tries to link
    regardless. Named `test_adding_a_move_line_to_a_picking_creates_its_move`,
    placed in `test_transfer_flow.py` (picking-level - `picking.move_ids`/
    `picking.state` are the whole point), new `# ---- Editing a done
    picking ----` section at the end of the file.
  - `test_put_in_pack_1..3` - User: "Keep 3 pack tests for now." First
    real content for `test_packaging.py` (bucket 3, was an empty
    scaffold). Read `stock.move.line.action_put_in_pack()`/
    `_get_lines_and_packages_to_pack()` (`stock_move_line.py` ~1176-1228)
    before writing anything, since the archive's own 3 variants looked
    similar enough on the surface to risk missing the real distinction:
    the actual rule is *picked-first filtering* - if any candidate line
    is `picked=True`, only picked lines get packed in that call (others
    ignored); if none are picked, every line with `quantity > 0` gets
    packed together. One `action_put_in_pack()` call always produces (or
    reuses) exactly one package for everything it packs - so "same
    package vs. different package" is purely a function of "one call vs.
    two calls", not of done-quantity state as the archive's phrasing might
    suggest. Ported fairly faithfully (the line-splitting mechanics on
    partial pick weren't worth reverse-engineering from the model code
    alone - ported close to the archive's own steps and verified
    empirically instead, same discipline as process point 13):
    `test_put_in_pack_splits_partially_picked_line_into_separate_packages`
    (`_1`: one move, pack 1-of-2 via `move.quantity = 1`, splits into a
    packed line + an unpacked remainder, packing the remainder afterward
    uses a different package), `test_put_in_pack_packs_multiple_reserved_lines_together_in_one_call`
    (`_2`: two products, neither line `picked`, a single call packs both
    into the same package), `test_put_in_pack_separate_calls_use_separate_packages`
    (`_3`: same two products, each individually marked `picked` before
    its own separate call, lands in different packages). All 3 passed
    against a real DB on the first try - the `_get_lines_and_packages_to_pack`
    read paid off, no guessing needed on assertions this time.
  Final: `test_packaging.py` 92 lines/3 tests (new file content),
  `test_transfer_flow.py` 304 lines/12 tests (11 + 1 new). Real DB run:
  `TestPackaging` + `TestTransferFlow` together 15/15, full `/stock` tag:
  106/106 passing, 0 errors. Combined across the five active bucket files
  (`test_move_reservation.py`/`test_warehouse_routing.py`/
  `test_transfer_flow.py`/`test_scrap.py`/`test_packaging.py`): **94/94
  passing, 0 errors, ~10,797 queries, ~11.9s**. `test_move.py` triage
  progress now 133 of 170 (78%).

