---
who: arm
when: 2026-12-02
scope: a batch of follow-ups on test_inventory_adjustment.py/test_move.py done just before the skill split (history 33-35), applied from a stash and reconciled onto the new STATE.md/tasks/decisions/history layout
tags: test_inventory_adjustment, test_move, TestStockMoveMultiStepPull, serial, lot, _enable_lot, _scrap, _create_scrap, test_packing, test_packaging, with_user, ir.access.csv, test_comparison_review.html, row-newnoarchivedorigin, --test-file, keep_difference, zero quantity move, _gather, _get_available_quantity
source: this session; distilled out of a ~135-line addition to the old monolithic SKILL.md that was carried in the stash, reorganized into this layout's rule/decision/state/history split
---

This work was done in the session right before the skill-split commit (history 33) landed, set aside as a `git stash`, and reconciled here afterward — onto `addons/stock/tests/` (unaffected) and onto the new reports layout (STATE.md/tasks/decisions/history replacing the old monolithic SKILL.md log, which this entry supersedes the stashed addition to). Full `/stock` tag at the end: **198/198 passing, 0 errors** (up from 197).

- **`test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location`
  strengthened.** Arnold: "The quant creation should create some move (ensure
  it's the case). And also verify that applying the inventory created new
  moves." Rewrote onto a fresh `inventory_mode=True` quant (no pre-existing
  quantity), asserting a distinct, separately-counted move for each of
  create/increase/decrease, each pinned to the product's own Inventory Loss
  location on the correct side.
- **Restored dropped assertions in
  `test_adding_an_untracked_quant_alongside_a_tracked_products_lots`**: both
  `_gather()` and `_get_available_quantity()` in strict/non-strict/no-lot
  variants. Arnold then caught `.filtered(lambda q: q.lot_id)` as looking like
  a crutch and asked to drop it — removing it broke the test
  (`AssertionError: 2 != 1`): `_get_gather_domain()`'s `lot_id` domain always
  includes untracked stock (`lot_id=False`) as a candidate, even under
  `strict=True` — the filter is load-bearing, not a workaround (STATE.md
  gotchas). Restored it, dropped only the explanatory comment per Arnold's
  follow-up ("remove the added comment").
- **`test_inventory_adjustment_frees_and_restores_a_chained_moves_reservation`
  moved into `test_move.py`'s `TestStockMoveMultiStepPull`**, per Arnold:
  "move it in test_move in the multistep pull class." Its own hand-wired
  two-move chain (`move_dest_ids` set by hand between two bare moves) was
  exactly what that class exists to replace — rewritten onto the class's own
  real, fully-linked pull chain (`self._sell()`) and its established
  `pick.quantity = 10; pick.picked = True; pick.picking_id._action_done()`
  idiom, not just relocated as-is. Renamed
  `test_inventory_adjustment_frees_and_restores_the_ships_reservation`
  (general lesson promoted to SKILL.md point 20).
- **`common.py` grew `_enable_lot()`**, wrapping the group-grant
  `test_requesting_a_count_marks_sibling_quants_in_the_same_location` needed
  (`stock.group_production_lot`, not on by default). Arnold's immediate
  follow-up ("enable it for both manager and user") made it grant to
  `self.user_stock_manager | self.user_stock_user` together rather than just
  the manager; switched the one call site, dropped the then-unused `Command`
  import from `test_inventory_adjustment.py`.
- **New sibling test `test_outdated_inventory_count_opens_a_conflict_wizard_keep_difference`**:
  faced with the same stale-count conflict as its sibling, "keep the
  difference" reapplies the original shortfall on top of whatever the quant
  actually is now, instead of reasserting the absolute counted number.
- **Dropped, then folded:
  `test_setting_both_quantity_and_inventory_quantity_together_raises`.**
  Arnold: "drop ... no real value", then "or just merge it in an existing
  test." First attempt merged it via `.write()` onto an existing quant — this
  would have been silently broken: `write()`'s own forbidden-fields check
  (`_get_forbidden_fields_write()`) doesn't cover `quantity`, only
  `create()`'s inventory-mode branch actually blocks setting `quantity` and
  `inventory_quantity` together (STATE.md gotchas). Caught before finalizing;
  folded in as a fresh `.create()` call appended to
  `test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location`
  instead, where it correctly raises `UserError`.
- **New test
  `test_counting_the_same_quantity_still_leaves_a_zero_quantity_move_as_a_record`**,
  reviving the real lesson behind the already-dropped archived
  `test_inventory_outdate_3`. Arnold asked directly for "a test that applies
  an inventory with the same quantity than before and ensures it creates a
  stock.move.line with 0 that just notifies an inventory has been made" — the
  archived test never actually asserted this, which is why it was dropped as
  redundant; `_apply_inventory()`'s own code confirms the lesson is real
  (unconditionally creates a move even for a diff of exactly 0, except under
  a `from_inverse_qty` context this suite never uses — STATE.md gotchas).
  General lesson promoted to SKILL.md point 21: a test dropped as "doesn't
  assert anything interesting" doesn't mean the *scenario* has no lesson in
  it.
- **Access-rights de-elevation, caught twice by Arnold in a row.** First on
  `stock.package`: "a user can't create a stock.package?" — then "same for
  the quant, I think the user can do everything by default." Checked
  `ir.access.csv` directly rather than assuming: `access_stock_package_stock_user`
  and `access_stock_quant_user` both already grant `stock.group_stock_user`
  (not just manager) full CRUD, and every test class already has that group
  via `_test_user_groups`. Stripped every `with_user(self.user_stock_manager)`
  occurrence for package/quant creation across `test_inventory_adjustment.py`,
  `test_move.py` and `test_warehouse_routing.py` and reran the full `/stock`
  tag to confirm, rather than assuming the access-table reading alone was
  sufficient. Promoted to SKILL.md point 18 and two STATE.md gotchas;
  `triage-packing`/`triage-quant` task notes updated so the next person
  triaging those archives doesn't rediscover it.
- **`_create_scrap()` + `_scrap()` merged** into one `_scrap(product,
  quantity, ..., validate=True, **values)`, per Arnold: "just keep _scrap with
  an arg to autovalidate or not" — same shape as `_receipt`/`_deliver`'s own
  `validate=` flag. All call sites in `test_scrap.py` switched to
  `validate=False` where manual control before scrapping was needed. `<GUIDE>`
  (`stock_tests.md`) updated to match (was still documenting two separate
  helpers).
- **`test_packaging.py` renamed `test_packing.py`** (`TestPackaging` ->
  `TestPacking`), per Arnold: "to avoid confusion between package and
  packaging" — decision `rename-test-packaging-to-test-packing`. `git mv`,
  `tests/__init__.py` import updated, `<GUIDE>`'s file-layout list updated;
  `sale_stock` has an unrelated same-named file (genuinely about
  `product.packaging`) left untouched.
- **Naming: `lot` -> `serial` for every `stock.lot` record created for a
  `product_serial`** product, across every currently-active file — decision
  `serial-not-lot-variable-naming`. Includes the record's own `name` field,
  not just the Python variable.
- **Workflow tip from Arnold**: `--test-file=path/to/test_file.py` is a
  shorthand for `--test-tags`, not a separate discovery path — promoted to
  SKILL.md point 19.
- **`test_comparison_review.html`: new-test-row convention corrected.**
  Arnold asked for new (non-archive-derived) tests to also show up in the
  comparison doc, "and often a reference [to] the test that probably led to
  its creation." First attempt added a whole new `<section>`
  ("New tests (not archive-derived)") — Arnold corrected it: "add the new
  test in the cluster they belong instead of a new section and add them a
  new tag." The doc already had exactly this pattern
  (`row-newnoarchivedorigin`, used for `test_deliver_without_stock`) — reused
  it instead of inventing a new one, placing
  `test_outdated_inventory_count_opens_a_conflict_wizard_keep_difference`
  inline in cluster `m4-c0` next to its sibling's row. Promoted into the
  "Where things live" description of `test_comparison_review.html`. A
  follow-up full re-sync (delegated to a background fork, per SKILL.md point
  17) then brought 47 distinct stale code panels (53 occurrences) back in
  line with current source across every touched file, fixed 4 mislabeled
  rows (`TestTransferFlow` vs `TestTransferFlowMultiStep`), updated the
  `test_packaging.py` -> `test_packing.py` location labels, cross-linked the
  `.write()`-vs-`.create()` merge's destination row, and reclassified
  `row-test_inventory_outdate_3` dropped -> kept. Final check: HTML parses
  cleanly, 325 unique ids, 83 links, 0 broken, 0 remaining stale panels.
- **Reconciling onto the skill split (this entry).** The stash predated the
  skill-split commit (history 33) by one session, so its own tracking-doc
  edits were written against the old monolithic `SKILL.md` log. Applied the
  stash (`git stash apply`, by sha, not a bare pop — the stack is shared);
  every code file and every still-existing report file (`00_MASTER_SUMMARY.md`,
  `dashboard.html`, `test_comparison_review.html`, `test_inventory.md`)
  auto-merged cleanly. Only `odoo-test-refactor/SKILL.md` conflicted (the
  split had cut it from ~241 KB to ~37 KB) — kept the new split version,
  discarded the stashed monolithic tail entirely, and re-distilled its
  genuinely new content (this entry, the two decisions above, four STATE.md
  gotchas, and SKILL.md points 18-21) by hand rather than replaying the old
  diff.
