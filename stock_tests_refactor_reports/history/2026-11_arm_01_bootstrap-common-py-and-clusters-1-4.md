---
who: arm
when: 2026-11-03 .. 2026-11
scope: archive set-up, minimal common.py, archive/test_move.py clusters 1-4 (basic in/out lifecycle, availability, unreserve, use reserved/unreserved move line)
tags: common.py, BaseCommon, ProductCommon, quick_ref, sudo, user_stock_manager, user_stock_user, _test_user_groups, picked, _validate_move, _validate_picking, picking_type_id, at_confirm, _action_assign, lot_name, _check_inventory, _in_move, _out_move, uom_pack_6, buckets, test_in_1, test_out_3, test_availability, test_unreserve, test_use_unreserved_move_line
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 1-418; "User" = arm
---

# `stock` tests refactor — state

State of the `addons/stock/tests` refactor (branch `master-tests-stock-ref-arm`),
read by the `odoo-test-refactor` skill right after its Step 0. The method and
the process rules live in `odoo-test-refactor/SKILL.md`; this file holds what is
specific to this module: progress, per-cluster log, `common.py` decisions, open
questions. Counts and helper lists below are snapshots - re-check them against
`<TESTS>/common.py`, `<GUIDE>` and a `grep` before relying on them. Paths use the
`<REPO>`/`<TESTS>`/`<GUIDE>`/`<REPORTS>` names resolved by Step 0.

## Current state

*(update this as work progresses — last updated 2026-11-03)*

- Archived all 30 pre-refactor test files to `addons/stock/tests/archive/` (`git mv`,
  not imported from `tests/__init__.py`, so none of them run). Repointed the 6
  cross-addon imports that depended on them at the time (done before User's §4
  correction below — harmless since already correct, but going forward don't repeat
  this for other modules until the final cleanup pass).
- `common.py` was first built by incrementally extending the archived original
  (`TestStockCommon(ProductVariantsCommon)`, `warehouse_1`, `productA..E`, etc.) —
  User then overruled this: deleted it and rewrote it from scratch, genuinely
  minimal this time (see "Helper API" below for what survived). Lesson for next
  time: "create a minimal common.py" means a real rewrite, not incremental trimming
  of the archived one — don't repeat the first attempt's mistake.
- `TestStockBatchCommon` (batch-picking setup) was dropped in the rewrite — no
  ported test needs it yet. Re-add once one does (plan step 2).
- All `common.py` helpers are smoke-tested against a real DB before being
  considered done (see process point 8).
- `cls.warehouse` switched from a freshly `.create()`d warehouse to the pre-made
  `stock.test_warehouse` test fixture (`base.test_company`) — User's correction,
  see process point 7. No more `sudo()` needed for `cls.warehouse` itself (only
  `_create_warehouse()` still needs it, for a genuinely new warehouse).
- `_create_move()` no longer uses `Move.new({...})` + `_convert_to_write(move._cache)`
  to simulate onchange defaults — User's correction: that pattern is legacy, not
  needed here. `stock.move`'s `uom_id`/`location_id`/`location_dest_id` are already
  `compute=..., precompute=True, store=True, readonly=False` fields in this version,
  so a plain `.create()` with just `product_id`/`location_id`/`location_dest_id`
  already computes the same defaults a real onchange would. Now: `.create()` with the
  three required values, then a `move[field_name] = value` loop over `**values`
  for overrides (setter, not a second `write()` call; item-assignment rather
  than `setattr()`, per User's later style correction) — confirmed via smoke
  test that both default computation and overrides still work.
- Switched base class again: `TestStockCommon(ProductCommon)` → `TestStockCommon(BaseCommon)`
  — User's correction. `ProductCommon` itself was judged to be more than stock needs
  (pricelist archiving, variant/pricelist groups, a second `service_product`); now
  `common.py` builds its own single `cls.product` directly off `BaseCommon`, the one
  fixture it creates itself rather than reusing test data (contrast with `warehouse`
  below). Renamed `storable_product` → `product` in the same change — it's the only
  product fixture now, no `ProductCommon.product` to collide with. Uses
  `quick_ref('uom.product_uom_unit')` / `quick_ref('product.product_category_goods')`
  (both real, always-loaded `product` data, not demo-only) instead of building a
  dedicated category/uom like `ProductCommon` used to.
- Renamed `_create_quant` → `_update_inventory` (User's correction, naming only —
  behavior unchanged, still a direct `stock.quant.create`).
- Added `_receipt(moves=(), **values)` / `_deliver(moves=(), **values)` — thin
  aliases combining `_create_picking(self.picking_type_in/_out, moves, **values)` +
  `_validate_picking()`, for the common "just get me a done receipt/delivery" case.
- Added `user_stock_user` (`stock.group_stock_user`, not manager) alongside
  `user_stock_manager` — User's request, for tests that specifically want to check
  behavior at the regular Inventory/User access level rather than Administrator.
  Confirmed via smoke test it can create and validate a picking on its own.
- Made explicit (comment on `_test_independent_company_xmlid`) that this setting
  does two things at once, both already true from the one line, not two separate
  mechanisms: every test runs under `base.test_company`, *and* that company is the
  only one in `env.companies`/`user.company_ids` — `base.test_company` has no
  `child_ids`, and `BaseCommon.setUpClass` sets `company_ids` to exactly
  `company | company.child_ids`. Confirmed via smoke test
  (`env.company == env.companies == base.test_company`, single-element). No new
  code needed here, User's request was already satisfied by the existing line —
  just made the "only company" consequence explicit in the comment.
- Dropped `categ_id` from `cls.product`'s `create()` — User's request, "not for
  now". It's not a required field on `product.template`, so omitting it is fine;
  `cls.product.categ_id` is simply empty until/unless a real test needs a category.
- `_validate_picking()` no longer sets `move.picked = True` directly — User's
  correction: that's not how a real user validates a transfer. Now: confirm →
  assign → optionally override quantities for a partial pick → `button_validate()`.
  `button_validate()` itself auto-fills any zero-quantity move to its full
  `product_uom_qty` (so the common "pick everything" case needs no explicit
  quantity-setting at all - `action_assign()` already reserved the full demand
  into the move lines), and if a move is still short of demand it raises the
  `stock.backorder.confirmation` wizard, which is now processed through
  `_process_backorder_wizard()` (keeping the backorder) instead of going around it
  via a direct `picking._action_done()` call. Confirmed via smoke test for both
  the full-quantity and partial-quantity-with-backorder cases.
- Built a global feature-area list for the 30 archived files (first via a fork
  over the reports folder, then refined four times on User's feedback) — now
  recorded in `00_MASTER_SUMMARY.md` §6b (supersedes §6's top-level grouping;
  §6's file-name-level detail is still useful once a bucket is triaged). Final
  9 buckets: **Transfer flow** (`stock.picking`-level behavior: confirm/assign/
  validate, chaining pickings, returns & exchanges, picking-tour UI) and **Moves
  & reservation** (`stock.move`/`stock.move.line`-level mechanics - putaway,
  reservation, removal strategy, scrap, UoM conversion, editing a done move -
  deliberately without a full picking flow) were one merged "Transfer flow &
  returns" bucket until User's latest request split it back into these two, by
  level (picking vs. move) rather than by topic; `test_move2.py` spans both and
  its exact split is still unverified (see §6b). Then: Packaging, Batch & wave
  picking, Inventory adjustments (quant CRUD/relocate + counts), Serial/Lot
  tracking, Warehouse config/routing/replenishment (merged three former
  buckets), Reporting & dashboards (merged reporting with the report/overview
  tour files), Multi-company. Two files deliberately have no standalone bucket,
  per User - `test_robustness.py` and `test_product.py` (Product/UoM setup) -
  both get folded into whichever topic each individual test concerns, during
  step 2 triage (not decidable without reading the file).
- Branch `master-tests-stock-ref-arm` has **zero commits of its own yet** — all work
  so far is uncommitted in the working tree. Rebased onto a freshly-fetched `master`
  (`7309196`, 2026-11-03) once User fetched it (this sandbox has no SSH access to
  GitHub itself); one real conflict (an import line in
  `addons/product_expiry/tests/test_generate_serial_numbers.py`), resolved.
- Plan step 1 (minimal `common.py`) is essentially done. Plan step 2 (go through
  the archived tests one by one, decide drop/adapt/keep) has started, on
  `archive/test_move.py` (170 tests, the biggest file) - process:
  1. I propose a simple→complex cluster order for the whole file (grouping its
     numbered-variant tests), User confirms or adjusts.
  2. One cluster/test at a time: I state the functional purpose (not code) and
     say whether something similar already exists in the new structure; User
     says what to do.
  3. Within each new bucket file, port tests in priority order - important/
     common scenarios first, less-important or maybe-drop-later ones lower in
     the file (User's instruction, not yet formalized beyond "write them in
     that order" - no in-file marker convention decided yet).
  First cluster done: "basic in/out lifecycle" (`test_in_1..3`, `test_out_1..3`
  in the archive). Found `test_out_3` doesn't actually belong there despite its
  name (it's about `move_type='one'` shipping-policy state propagation across a
  3-move picking, not a basic lifecycle) - deferred to a later cluster, flagged
  to User rather than silently included or dropped.
  Ported 5 tests into `test_move_reservation.py` (bucket: Moves & reservation),
  renamed descriptively and de-numbered: `test_receive`, `test_receive_lot`,
  `test_receive_serial`, `test_deliver`, `test_deliver_non_storable` (User's
  naming correction: drop a trailing "_product" - implicit in a stock-move
  test - and "storable" for the default/common case; only name the exception,
  "non_storable"; "lot"/"serial" not "lot_tracked"/"serial_tracked").
  New `common.py` helpers added, demand-driven by this cluster:
  - `_create_product(**values)` (classmethod, `sudo()` - product create/write
    needs `product.group_product_manager`, which `stock.group_stock_manager`
    does **not** imply). `cls.product`/`cls.product_lot`/`cls.product_serial`
    in `setUpClass` now go through it instead of a raw `.create()`.
  - `_validate_move(move, quantity=None, backorder=True)` - confirm/assign/
    validate a standalone `stock.move` with no picking involved. User's
    follow-up correction: originally set `move.picked = True` unconditionally
    (justified at the time as "no picking, no `button_validate()` to do it for
    us") - User pushed back again, so dug further: `button_validate()` itself
    never sets `picked` either, it's `stock.picking._pre_action_done_hook()`
    that does (`if has_quantity and not has_pick: picking.move_ids.picked =
    True`), a *picking*-only method. `_validate_move` now replicates that exact
    condition instead of setting it unconditionally, and takes a `backorder`
    kwarg passed through as `_action_done(cancel_backorder=not backorder)`
    (default `True`, matching `_validate_picking`'s default of keeping a
    backorder). Hard constraint confirmed by reading `stock.move._action_done()`:
    `picked` truthy is a real precondition for a move to be processed at all
    (excluded from `moves_todo` otherwise, state never reaches `done`) - it
    can't be avoided outright for a bare move, only set conditionally instead
    of unconditionally. Verified via smoke test: partial quantity +
    `backorder=True` (default) creates a backorder move for the remainder;
    `backorder=False` cancels it instead.
    **Resolved**: after User pushed back again ("You should never use picked.
    Doesn't the system set it during action_done?"), finished tracing every
    candidate auto-set path - `stock.move.line.picked`'s own compute
    (`@api.depends('state')` + an `auto_pick_move_lines` context flag, but that
    flag is only set by `action_show_details()`, a UI popup helper, never by
    `_action_done()`/`button_validate()`), move-line creation during
    `_action_assign()` (copies `picked` from the move at creation time, which
    is `False` then), and `_prepare_move_line_vals()`/
    `_set_quantity_done_prepare_vals()` (neither ever sets a `'picked'` key).
    None of them set it - confirmed the *only* mechanism in the whole module is
    `stock.picking._pre_action_done_hook()`, which a bare move never goes
    through. User confirmed: keep the current conditional-replication design,
    it's correct and as close to "untouched" as actually possible here.
  - `_in_move(product, lot_names=None, validate=True, **values)` /
    `_out_move(product, validate=True, **values)` - aliases combining
    `_create_move(product, self.supplier_location/self.stock_location, ...)` +
    `_validate_move()`, mirroring `_receipt`/`_deliver` at the move level.
    User's request, "to simplify the code and make it easily readable" - first
    applied to `test_receive`/`test_deliver`/`test_deliver_non_storable` (no
    steps needed between create and validate). User then asked to "adapt other
    in with serial and lot" too - `test_receive_lot`/`test_receive_serial`
    needed to set `lot_name` between confirm and validate, so extended `_in_move`
    with `lot_names` (a list, one name per move line once reserved: a single
    name for a lot, one per unit for a serial) rather than leaving those two as
    the only tests still using `_create_move`/`_validate_move` directly.
    Tradeoff noted but accepted: `test_receive_lot` lost its explicit
    pre-lot-assignment assertion (`move.move_line_ids.quantity_product_uom == 5`
    checked *before* naming the lot, to show reservation doesn't depend on
    tracking info) - `_in_move` doesn't expose that mid-flow state, a helper's
    config knobs shouldn't grow test-specific assertions just to preserve it.
    User then asked for a `validate=True` kwarg on both "so you can use them
    more often" - `validate=False` returns the move freshly created (and, if
    `lot_names` was given, confirmed) instead of validated, so callers that only
    need a draft/reserved move (e.g. checking `move.availability`) can use the
    alias too rather than falling back to raw `_create_move`. Applied to
    `test_availability_enough_stock`/`test_availability_not_enough_stock`
    (`self._out_move(self.product, product_uom_qty=100, validate=False)`). All
    7 tests in `test_move_reservation.py` now go through `_in_move`/`_out_move`.
    User's next request: "update the common file to use default picking type
    since it's the reality" - `_create_move()` now always sets `picking_type_id`
    (receipt/delivery/internal transfer inferred from the locations, "use
    internal type if it's not an in or out" per User), since a move genuinely
    always has one outside of our tests. This surfaced an important behavioral
    fact, confirmed by reading the source: `stock.picking.type.reservation_method`
    defaults to `'at_confirm'`, and `stock.move._action_confirm()` ends with
    `moves._filtered_for_assign()._action_assign()`
    (`_should_assign_at_confirm()`: true if the move bypasses reservation
    entirely - always true for a receipt, external source - *or* the picking
    type's `reservation_method == 'at_confirm'`, the default). So with a real
    `picking_type_id` now always set, **confirming a move already reserves it
    in the common case** - calling `_action_assign()` right after
    `_action_confirm()` out of habit is redundant for receipts always, and for
    deliveries/internal transfers too whenever the picking type keeps the
    default reservation method. User's instruction, applied so far only to
    receipts (explicit: "never call action_assign after a confirm for
    reception it's implicit") - `test_reassign_receipt_grows_with_demand`
    dropped both its explicit `_action_assign()` calls (one right after
    confirm, one after growing `product_uom_qty` - neither needed, confirmed
    passing via real DB). Left delivery-side explicit `_action_assign()` calls
    (`test_reassign_serial_creates_new_lines`) alone for now - not yet asked to
    generalize that far, and `reservation_method` is a per-picking-type
    *setting* (could be overridden), less structurally guaranteed than a
    receipt's location-based reservation bypass; revisit if User asks to apply
    this more broadly. `test_receive_lot`/`test_receive_serial` dropped their
    now-redundant explicit `picking_type_id=self.picking_type_in.id` kwarg to
    `_in_move()` since it's the default now. All 9 tests in
    `test_move_reservation.py` reverified against a real DB after this change.
  - Follow-up correction: `test_reassign_serial_creates_new_lines` was built on
    a `_create_picking()` + `picking.move_ids` wrapper, reasoned (at the time)
    to be load-bearing - a bare move without a picking reserved a serial-tracked
    product in bulk instead of one-unit-per-line. User's "should use the move
    and not the picking" prompted re-testing that conclusion now that
    `_create_move()` always sets `picking_type_id` - and it turned out the
    picking itself was never the real factor, `picking_type_id` was (same root
    cause as the earlier lot-resolution bug, different symptom). Rewrote using
    `_out_move(..., validate=False)` + manual `_action_confirm()`/`_action_assign()`,
    no picking. Also dropped the first explicit `_action_assign()` there too -
    confirm alone already partially reserves it now (same implicit-assign fact
    as the receipt case, this time via the picking type's default
    `reservation_method`, not reservation-bypass).
  - Run as the regular Inventory/User instead of the default restricted test
    user, since none of `test_move_reservation.py`'s scenarios need
    Administrator access - User's request, first as `@users('stock_user')` on
    every test method, then simplified further: "make the class using
    stock_user by default instead of flagging each test" -
    `_test_user_groups = ('stock.group_stock_user',)` on the class instead (the
    standard `BaseCommon` mechanism, builds its own `self._test_user` with
    that group - a distinct record from our own `user_stock_user` fixture,
    same group). Removed all 9 `@users()` decorators and the now-unused
    `from odoo.tests import users` import; pattern going forward is: set
    `_test_user_groups` at the class level for the common case, override a
    specific test needing more access with `@users('stock_manager')`. Only
    affects direct `self.env` calls in a test body - `common.py`'s helpers
    still elevate internally (`with_user(self.user_stock_manager)`, `sudo()`)
    regardless of the acting test user. All 9 tests reconfirmed via real DB.
  - Continued the availability cluster: `test_reduce_demand_on_partial_reservation`
    (test_availability_8 - reducing demand on a partial reservation makes it
    fully reserved), `test_overpicking_unreserves_other_move` (test_availability_4
    - validating a move for more than its own reservation steals another move's
    reserved stock, unreserving it), `test_reservation_skips_negative_lot`
    (test_availability_3 - a negative quant on one lot doesn't block reserving
    from a different positive lot). No new fixtures needed; creating a
    `stock.lot` directly works fine as the class-default `stock_user`, no
    access error. User's two follow-up corrections: moved these 3 tests to the
    end of the file instead of their "logical" spot among the availability
    tests (see process point 11), and `test_reservation_skips_negative_lot`
    now also asserts `move.move_line_ids.lot_id == lot2` - the original only
    checked the move got reserved at all, not which lot it actually picked,
    the real point of the scenario. 12 tests total in `test_move_reservation.py`
    at that point, all reconfirmed via real DB.
  - Finished the availability cluster's last three: `test_reservation_respects_uom_rounding`
    + `test_reservation_respects_uom_rounding_across_quants` (test_availability_6/7
    - a move in a coarser UoM than the quants only reserves on a whole-UoM
    boundary) and `test_reservation_updates_with_move_quantity`
    (test_availability_10 - reservation ordering across several locations/lots/
    a package, recomputed as `move.quantity` changes). User's steer: add a
    `_create_location()` helper to `common.py` for the sub-locations (added,
    paired with `_create_warehouse`), but fetch `uom_dozen` locally at the top
    of each test that needs it rather than promoting it to a shared fixture -
    narrow/specific need, not demand-driven-justified as a common.py addition.
    One access-rights gap found via smoke test: editing a product's `uom_ids`
    needs `product.group_product_manager` (the class-default `stock_user`
    doesn't have it) - fixed with `.sudo()` inline in that one test, same
    reasoning as `_create_product`'s `sudo()`. All 15 tests in
    `test_move_reservation.py` reconfirmed via real DB - **availability cluster
    is now fully triaged**. Still open before the next cluster:
    `test_product_tree_views` (flagged as misplaced/candidate-drop, not yet
    decided) and the historical-quantity pair (`test_past_quantity`,
    `test_past_availability_in_strict_mode`) were deliberately held out of this
    cluster (see the original cluster-order message) - not yet discussed with
    User.
  - Follow-up, prompted by User asking what `quick_ref` does if the record it
    points at gets edited or deleted: it does no existence check (its own
    docstring says so) - it just resolves the xmlid to `(model, id)` and
    `.browse()`s it, so editing is harmless (fields just read current state)
    but a delete only surfaces as `MissingError` the next time a field is
    actually accessed, possibly in a later test, far from the real mistake.
    This led to replacing `cls.uom_pack_6`'s `quick_ref('uom.product_uom_pack_6')`
    with a created `uom.uom` (relative to `quick_ref('uom.product_uom_unit')`,
    `sudo()` - `uom.uom` create/write needs `base.group_system`) - justified
    because `product_uom_pack_6` is regular (non-test) data and even
    explicitly listed in `UomUom._unprotected_uom_xml_ids` (deletable by a
    normal user). First pass also did the same for `supplier_location`/
    `customer_location` (replacing `quick_ref('stock.stock_location_suppliers'/
    '_customers')` with created `stock.location` records) - User reverted that
    part: "nothing work if he edit it anyway" - these two are so foundational
    (default `res.partner.property_stock_supplier`/`_customer`, etc.) that a
    test breaking one would break stock behavior broadly and obviously, not
    just fail our tests later in a confusing way, so the usual quick_ref risk
    doesn't add much there. Net rule now in `stock_tests.md`: reference
    existing data for genuinely test-only records (`stock.test_warehouse`) and
    for regular data foundational enough that breaking it has wide, obvious
    fallout (`supplier_location`/`customer_location`); create your own copy
    for regular data narrow/isolated enough that a test could plausibly touch
    it without that fallout (`uom_pack_6`). All 15 tests reconfirmed via real
    DB after both the create and the revert.
  - User's next correction: "don't do sudo in the test, use the manager for
    it instead" (about `test_reservation_respects_uom_rounding`'s two sudo()
    calls - editing `self.product.uom_ids` and `decimal.precision.digits`).
    Checked first whether skipping the decimal-precision override entirely
    was an option (it wasn't incidental - without it the move landed in
    `partially_available` instead of `confirmed`, confirmed via smoke test;
    kept it). Both operations genuinely need rights `user_stock_manager`
    didn't have (`product.group_product_manager` for the product write,
    `base.group_system` for decimal.precision) - rather than leave `sudo()`,
    extended `user_stock_manager`'s groups to
    `stock.group_stock_manager,product.group_product_manager,base.group_system`
    and switched both call sites to `with_user(self.user_stock_manager)`.
    Side effect noticed and acted on: `base.group_system` implies
    `base.group_erp_manager`, which is exactly what `_create_warehouse()`'s
    own `sudo()` was working around (`res.groups` write via
    `_check_multiwarehouse_group`) - converted that one too, and
    `_create_product()`'s `sudo()` (needed `product.group_product_manager`,
    now covered) - **no more `sudo()` calls anywhere in `common.py` or
    `test_move_reservation.py`**; `with_user(self.user_stock_manager)`
    covers every case so far. Added `cls.uom_unit = cls.quick_ref('uom.product_uom_unit')`
    as a proper shared fixture in the same pass (was previously only inlined
    via `quick_ref()` calls in a couple of places) - User's request, used it
    in `_create_product()` and in `test_reservation_respects_uom_rounding_across_quants`'s
    assertions instead of `self.product_serial.uom_id`. That same test also
    gained real assertions for "6 move lines, each in unit UoM, each with its
    own lot" (`len() == 6`, `.uom_id == self.uom_unit`, `.lot_id == lots`) -
    previously only checked `.uom_id` once with no line-count or per-lot
    check. Verified along the way that Odoo relational fields (Many2one etc.)
    support direct multi-record attribute access without `ensure_one()`
    (`_Relational.__get__` has an explicit multi-record branch that
    aggregates, unlike the generic `Field.__get__`) - so
    `move.move_line_ids.lot_id` on 6 lines correctly returns the union of all
    6 lots, no `.mapped()` needed. All 15 tests + a full `/stock` tag run
    reconfirmed via real DB.
  - Next cluster: **unreserve** (`test_unreserve_1..6` in the archive).
    `test_unreserve_1`/`test_unreserve_3` were genuine duplicates (3 is just 1
    plus quant-level detail checks) - merged into one
    (`test_unreserve_restores_available_quantity`). Kept the other four
    distinct: `test_unreserve_partial_reservation` (4, partially-available
    move), `test_unreserve_packaged_quant` (2, package),
    `test_unreserve_across_multiple_quants` (5, reserved across 2 separate
    quant rows), `test_unreserve_with_negative_quant` (6, negative+positive
    quant pair). 5 tests total, appended at the end of
    `test_move_reservation.py` (20 tests now). All verified via real DB.
    `stock.package` creation needs no elevated user (confirmed empirically,
    already true in the earlier `test_reservation_updates_with_move_quantity`);
    direct `stock.quant` creation still needs
    `with_user(self.user_stock_manager)` like the rest of the file.
    `_check_inventory` later extended with `package`/`owner` (see its own
    entry below) and applied to `test_unreserve_packaged_quant`'s two calls
    (now pass `package=package`) - all 20 tests reconfirmed via real DB.
  - Next cluster: **use reserved/unreserved move line** (`test_use_reserved_move_line_1..2`,
    `test_use_unreserved_move_line_1..4` in the archive) - all 6 are
    variations on "a move can steal stock already reserved by another move",
    already the core of `test_overpicking_unreserves_other_move`. Heavy
    pruning here: kept only `test_validating_move_line_steals_other_moves_reservation`
    (untracked) and its lot variant `test_validating_move_line_steals_other_moves_lot_reservation`
    (both from `test_use_unreserved_move_line_1`/`_2`) - the distinct mechanic
    worth keeping is manually injecting a move line via `write()` on a move
    that couldn't reserve anything, then validating it, still stealing
    another move's reservation. Dropped: `test_use_reserved_move_line_1`/`_2`
    (narrow variations of the same steal mechanic, redundant with what's
    kept), `test_use_unreserved_move_line_3` (an internal regression guard
    for `_free_reservation` not double-processing move lines, not
    illustrative feature behavior), `test_use_unreserved_move_line_4`
    (`picking.do_unreserve()` + reassign after zeroing demand, overlaps with
    `test_reduce_demand_on_partial_reservation`/`test_overpicking_unreserves_other_move`
    already covered). 6 archived tests -> 2 new ones, both appended at the
    end of `test_move_reservation.py` (22 tests now). This is the biggest
    pruning ratio so far - flagged to User in the same turn rather than
    silently dropping 4 of 6, consistent with how `test_product_tree_views`
    was flagged earlier. All 22 tests verified via real DB.
  - `_check_inventory(product, {location: qty, ...}, lot=None, package=None,
    owner=None)` - asserts available quantity per location in one call,
    optionally scoped to one `lot` (lot/serial) via `lot_id`, `package` via
    `package_id`, and/or `owner` via `owner_id`; a negative `qty` auto-passes
    `allow_negative=True` (otherwise `_get_available_quantity` clamps a
    negative result to 0, which would make a negative expectation unsatisfiable
    silently different from "actually fine, zero"). History: started lot-only,
    extended with `lot` first (so `test_receive_lot`/`test_receive_serial` can
    check per-lot/per-serial quantity through it too, not just gather+assert
    manually), then `package`/`owner` (so `test_unreserve_packaged_quant` can
    check the correct package specifically, not just an aggregate total that
    happens to match). Said to prefer it over calling `_gather()`/
    `_get_available_quantity()` directly in a test body in general. One
    `_gather()` call remains in `test_receive_lot` - it's checking `in_date`,
    not a quantity, so `_check_inventory` doesn't apply there; flagged rather
    than silently left in without explanation.
  Real bug found via smoke-testing, not guessable from reading the archived
  test alone: a lot/serial-tracked `stock.move` created *without*
  `picking_type_id` fails `_action_done()` with "You need to supply a Lot/
  Serial Number", even after setting `move_line.lot_name` - because
  `stock.move.line._exclude_requiring_lot()` requires `move_id.picking_type_id`
  (or `is_inventory`/`lot_id`/`is_scrap`) to even attempt resolving `lot_name`
  into a `lot_id`; without it, a tracked line with only `lot_name` set is
  treated as having no lot at all. Fix: pass `picking_type_id=self.picking_type_in.id`
  to `_create_move()` for `test_receive_lot`/`test_receive_serial`. The
  original archived `test_in_2`/`test_in_3` already did this (in their
  `.create()` dict) - `test_in_1` (untracked) didn't need it, which is why this
  wasn't obvious until actually running the lot/serial variants.
- Target file layout by feature area is only a draft proposal (`00_MASTER_SUMMARY.md`
  §6), not yet approved as final — plan step 2's drop/adapt/keep decisions and plan
  step 3's structure/reference docs will likely refine or replace this draft.
- Dead end, don't repeat: briefly tried to temporarily re-enable the archived tests
  to measure a pre-refactor time/query baseline. User overruled this — we never run
  the archived tests, full stop (see §3). Both `tests/__init__.py` and
  `tests/archive/__init__.py` were reverted back to their reference-only state.
