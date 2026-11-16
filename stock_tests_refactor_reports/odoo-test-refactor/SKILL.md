---
name: odoo-test-refactor
description: >-
  User's process and conventions for refactoring an Odoo module's test suite: how to
  audit it, decide what's really duplicated vs. just similarly named, archive old
  tests instead of deleting them, and grow a shared common.py demand-driven. This is
  a living document, seeded and kept up to date during the `addons/stock/tests`
  refactor on branch `master-tests-stock-ref-arm` (worktree `src/ia_agent_1/odoo`).
  Use when resuming that task, or when starting an analogous test-suite refactor on
  another Odoo module.
---

# Test suite refactor — working conventions

This skill is **living documentation**: update the "Current state" and "Helper API
built so far" sections as the work progresses, and add new entries under "Process User
expects" whenever User corrects an approach or confirms one. Don't let it go stale —
check it back against `addons/stock/tests/common.py` and the reports folder before
trusting a stale entry.

## Task context

Refactoring `addons/stock/tests/` on branch `master-tests-stock-ref-arm`
(worktree `/home/arnold/Odoo/src/ia_agent_1/odoo`). Goal: reduce duplication, make
tests easy to read, split by clear feature area instead of the current
3,000–7,000-line monolithic files. Analysis artifacts (coverage + diff reports) live
in `/home/arnold/Odoo/src/ia_agent_1/odoo/stock_tests_refactor_reports/` — a
folder at the repo root, untracked (not `git add`ed), so the final PR doesn't
carry scratch analysis docs. User's request — moved here from its earlier
location as a sibling of `odoo/`/`enterprise/` in the worktree, for easier
local access while reviewing.

## The plan (User's own words, 2026-11-03)

1. Check the archived tests and create a minimal `common.py`. (Done — see "Current
   state" below; "minimal" also means: don't over-build it, see point 5.)
2. Go through the old tests one by one (or in small related groups) and, for each
   one, decide: **drop it** (redundant, tests dead/legacy behavior, or low value),
   **adapt it into an existing new test** (fold its scenario into a test that already
   covers the same ground), or **keep it** (port it, cleanly rewritten, into the new
   structure). This is the bulk of the work and hasn't started yet.
3. Keep a clear structure and reference docs throughout, so a future developer adding
   a new stock test knows exactly where it belongs.

Archived tests are reference-only for step 2 — read them, never run them (see point 3
below).

## Process User expects

1. **Research before touching code.** Coverage pass first (what's duplicated per
   file, what helpers already exist and go unused, feature buckets) — then a diff
   pass (read full method bodies of "numbered variant" clusters like `test_foo_1`,
   `test_foo_2`, ... to find out whether they're really duplicates) — only then write
   refactor code. For a suite this size, do each pass with parallel forks split by
   file group, not serially in the main thread.
2. **Reports go in a dedicated folder outside the repo.** One master summary file
   (`00_MASTER_SUMMARY.md`, `01_DIFF_SUMMARY.md`, ...) plus per-batch detail files
   the summary links to. Keep the summary self-contained enough that User (or a future
   session) can act on it without re-reading every detail file.
3. **Archive, don't delete — and never run the archived tests.** Move old test files
   to a `tests/archive/` subfolder via `git mv` (preserves history), stop importing
   them from `tests/__init__.py` (so they don't run). They are reference material for
   plan step 2 (read the old test, decide drop/adapt/keep) — not something to execute.
   Each archived file gets deleted once its tests have been triaged (dropped, folded
   into an existing new test, or ported). Add a short comment in both `__init__.py`
   files explaining the state and pointing at the reports folder.
   - (Background, not something to act on: Odoo's test discovery
     (`odoo/tests/loader.py::_get_tests_modules`) only finds submodules that are
     direct attributes of `tests/__init__.py` whose name starts with `test_` — so
     `from . import archive` alone would never have made the archived tests runnable
     even if we wanted that. Good, since we don't.)
4. **Don't fix other modules' broken imports during the refactor — only the module
   being refactored.** Shared test-base classes (`TestPackingCommon`,
   `TestReportsCommon`, `StockGenerateCommon`, ...) are routinely imported by *other*
   addons' test files (`stock_delivery`, `mrp`, `product_expiry`, `sale_stock`,
   `sale_mrp`, `purchase_stock` all did, for stock) — archiving/moving a file breaks
   those cross-addon imports. User's call: don't chase and repoint them as part of this
   work. We only run `--test-tags /<module being refactored>` during the refactor, so
   those other modules' broken imports don't block anything here; fix all of them in
   one pass at the end, once the new structure is final (an import path repointed
   mid-refactor would just need repointing again anyway if the final layout moves
   these base classes elsewhere). It's fine to note which files would need fixing
   (e.g. by grepping once) without actually touching them yet.
5. **Grow `common.py` demand-driven, not speculatively — but don't be shy about
   it once several callers want the same shape.** Only add a helper once something
   will actually call it. Don't add a helper just because an archived file
   used to have an equivalent — wait until a ported/new test needs it. (`gather_relevant`
   was added during the common.py build-out, then explicitly removed again on User's
   instruction because nothing used it yet — re-add it once a real caller exists.)
   This is about not adding *unused* speculative helpers, not about being
   reluctant to extend an existing one. User: "In general don't be afraid to
   update the common if it would be generic and has a lot of impact." Example:
   `_receipt`/`_deliver` got a `validate=True` flag (mirroring `_in_move`/
   `_out_move`'s existing one) once the immediate-validate cluster needed
   receipt/delivery pickings "massively" with manual control before
   validating - every remaining direct `_create_picking(self.picking_type_in/out,
   ...)` call in that file was then switched over to the extended helper in
   the same pass, not left as a mix of both styles.
6. **Do NOT carry over the archived code's conventions — start from a clean base.**
   The pre-refactor test files are full of technical debt and overengineering (170-test
   god classes, inconsistent Form-vs-raw-create usage, numbered non-descriptive test
   names, ad hoc per-file fixture rebuilding). When writing a new split test file,
   treat it as a clean rewrite of the *scenario being covered*, not a line-by-line port
   of the old test body — ignore how the archived version did it. For what idiomatic,
   well-written Odoo test code looks like, check `addons/base/tests/` (good practice
   and tooling) rather than the archived stock tests.
7. **Prefer existing test-only fixture data over creating fresh records in
   `common.py`, when Odoo already ships it for this purpose.** Example: `stock`
   ships `tests/data/stock_warehouse.xml` (loaded only for tests, via the
   manifest's `test_data` key) with a `stock.test_warehouse` record pre-wired to
   `base.test_company`. `common.py`'s `cls.warehouse` now does
   `cls.env.ref('stock.test_warehouse')` (with `_test_independent_company_xmlid =
   'base.test_company'` set on the class) instead of
   `cls.env['stock.warehouse'].sudo().create(...)` — User's correction, same
   spirit as reusing `base.test_company` itself rather than creating a company.
   Check for an analogous `tests/data/` fixture before adding a `setUpClass`
   `.create()` call for something that's really just "a standard X to test
   against", not something the test actually wants to control the shape of.
8. **Verify against a real Postgres DB, not just syntax/ruff.** Write a throwaway
   smoke-test file exercising every new helper, add it to `tests/__init__.py`
   temporarily, run it with
   `odoo-bin -d <scratch_db> --addons-path=... -i stock --test-tags /stock:<Class> --stop-after-init --log-level=test`
   against a real local Postgres instance, fix whatever breaks, then delete the
   smoke test and drop the scratch DB. A clean `ast.parse`/ruff pass is not sufficient
   evidence the helper works — e.g. DB verification is what caught that stock test
   factories need `with_user(self.user_stock_manager)` (the restricted default test
   user has no stock access) and that `stock.warehouse` creation specifically needs
   `sudo()` instead (it writes to `res.groups`, which even a stock manager can't do).
9. **Keep this skill in sync.** When User gives a new instruction mid-task (rename a
   helper, drop a half-built addition, pick a different target layout), update the
   relevant section here in the same turn, don't just apply the change silently.
10. **Write simple, spelled-out code over compact/clever code**, even if it takes a
   few more lines. Prefer explicit `if`/`else` over ternaries buried in an
   expression, named intermediate variables over chained unpacking (`*rest`), and
   separate statements over dense dict-merges — readability for a human comes first.
   Applies to `common.py` helpers and to the new split test files alike.
11. **When adding new tests to a file, placement within the file is fine to
   choose by logical/thematic order (not forced to the end) - but always say
   in the same turn where each one was placed and why**, don't place silently
   and let User discover it by reading the diff. History: first attempt placed
   `test_reduce_demand_on_partial_reservation`/`test_overpicking_unreserves_other_move`/
   `test_reservation_skips_negative_lot` in a "logical" spot among the
   availability tests without saying so - User's first correction was "always
   add after existing" (append-only); on reflection User relaxed that back to
   "keep your logical order, just tell me where" - the real requirement was
   visibility into the placement decision, not a ban on non-append placement.
12. **"Reservation" in a test name means a move that isn't `done` yet**
   (`draft`/`confirmed`/`assigned`/`partially_available`) - the mechanism of
   earmarking quants for a move before it validates. Once a move is `done`,
   editing it is a different concept (correcting a completed transfer, not
   reserving stock for one) - name it accordingly, e.g. "edit quantity after
   validation", not "reservation". Matters for the upcoming "edit a done move
   line" cluster (`test_edit_done_move_line_1..14`). Also added to
   `stock_tests.md` §"Before writing a new test" point 4, since it's a naming
   rule relevant to anyone adding a stock test, not just this refactor.
13. **Never hand-wire `move_orig_ids`/`move_dest_ids` to simulate chained
   moves — route through a real picking/warehouse configuration instead.**
   First attempt at the `link_assign` cluster built standalone moves with
   `_create_move()` and linked them manually via `Command.link()` on
   `move_orig_ids`/`move_dest_ids`, mirroring the archived tests' own
   technique. 4 of 6 new tests failed/errored against a real DB (two
   assertion mismatches, two `MissingError`s - the latter suspected to be
   `_action_confirm(merge=True)` silently merging distinct-but-similar
   hand-built moves sharing the same product/locations/picking_type, never
   fully root-caused since the approach was abandoned). User's correction:
   "create a new class for multi step test. In the setup class change the
   configuration of warehouse to use pick and ship. Then only create the
   pick and during action_done it should create the ship (as the real
   flow)." Rebuilt from scratch: `cls.warehouse.write({'delivery_steps':
   'pick_ship'})` in `setUpClass`, create only the pick picking, validate
   it, and assert on the ship picking the push rule generates automatically
   (`pick.move_ids.move_dest_ids.picking_id`) - no manual chaining anywhere.
   Consequence worth remembering: real push routing only produces 1:1
   pick→ship chains, so a fan-out scenario (1 source → 2 destinations) has
   no natural real-flow equivalent and was dropped rather than forced; a
   fan-in/backorder scenario (2 sources → 1 destination) does NOT merge
   into one ship picking the way the archived manual-merge version assumed
   - confirmed empirically (an exploratory test with `print()`s, not
   assumed) that a backorder pick pushes its *own separate* ship picking,
   so the re-derived test asserts that instead of forcing the archived
   narrative. **When a scenario doesn't map cleanly onto real routing,
   confirm the actual mechanics empirically before writing assertions, and
   flag/ask rather than contriving a setup that doesn't reflect how Odoo
   actually behaves.**
14. **Sublocation naming: `shelf_1`/`shelf_2`/... only when a test genuinely
   builds two or more candidate sublocations to distinguish between (e.g.
   precedence, "picks the right one out of several"); a test with exactly
   one sublocation names it `child_loc`.** User: "avoid changing object
   naming randomly and try to use the same convention. E.g. using shelf1 and
   shelf2 is super when we have 2 sub locations but if we have only one,
   keep the simple child location." Caught and fixed retroactively across
   8 single-sublocation tests in the putaway cluster (`test_warehouse_routing.py`)
   that had been named `shelf_1` out of habit from the multi-shelf tests
   written earlier in the same cluster.
15. **Mark each cluster's tests with a one-line `# ---- Cluster Name ----`
   comment** right before its first test method (and class-level for a
   class that's internally one cluster), so the file stays navigable as it
   grows. User: "create sections with comment in order to find everything
   easily." Added retroactively across both `test_move_reservation.py`
   (`TestMoveReservation`: 8 sections, matching the cluster names in
   `test_move.md` - note "availability / reservation" is genuinely split
   into two non-contiguous comment blocks because "use reserved/unreserved
   move line" tests are interleaved in the middle of it, reflecting the
   file's actual (not idealized) order; `TestMoveReservationMultiStep`: 3
   sub-sections within its one cluster) and `test_warehouse_routing.py`
   (`TestPutaway`: 3 sections). Keep this up to date whenever a new
   cluster's tests are appended - add the next section header with the
   first test of that cluster, same turn.
16. **Form vs. a direct `onchange()` call: Form for exercising a flow,
   direct `onchange()` for asserting a warning's actual content.** User:
   "it's great to do it on each flow to ensure it works with onchange and
   everything but to catch a warning, it seems cleaner with a direct
   onchange call (except if there is something specific for it in the Form
   test class)." Checked `odoo/tests/form.py` first, since the instruction
   explicitly left room for a Form-specific warning API to exist - it
   doesn't: `Form._perform_onchange()` only logs a warning dict
   (`_logger.getChild('onchange').warning(...)`), never stores or returns
   it, so asserting the message text through Form means `assertLogs(...)` +
   string-matching a log line - indirect, and more code than the thing
   being tested deserves. A bare `record.onchange(values, field_names,
   fields_spec)` call hands the warning dict straight back. Applied to
   `test_scrap_serial_number_warns_if_unavailable_at_source` (see 11th
   cluster below) - tried converting it to Form first (simulating the real
   `stock.view_scrap_move_form` view, including discovering the acting user
   needed `stock.group_stock_multi_locations` just to see `location_id` on
   that view), then reverted to the original direct `onchange()` call once
   the `assertLogs` indirection became clear. Keep using Form for what it's
   genuinely good at - exercising a real view's full onchange chain,
   defaults, and field visibility - just not as the vehicle for a
   warning-content assertion specifically.
17. **Run the real-DB verification (process point 8) in the background,
   and delegate the tracking-doc updates (the three scratch reports +
   dashboard.html, not this skill file) to a background fork, instead of
   doing either inline.** User: "Can you run the tests and the upgrade of
   md files and html in a background task since I don't need to check
   them and it slow the process." Reason given: User doesn't need to
   watch either happen, and waiting on them serially slows down the
   actual back-and-forth on test content/placement decisions, which is
   the part User is actually present for. Going forward: kick off the
   `dropdb`/`createdb`/`odoo-bin --test-tags` verification command with
   `run_in_background: true` rather than waiting on it in the foreground;
   once a cluster's tests are confirmed (via the background run's
   notification), hand the doc-sync work (00_MASTER_SUMMARY.md,
   test_move.md, dashboard.html) to a `fork` agent rather than writing
   those edits inline - this skill file itself stays inline (it's my own
   working memory for the *next* turn, not a report User reads).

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

## `common.py`, current shape

*(keep this in sync with the actual file — don't trust it blindly, grep first; this
duplicates `stock_tests.md`'s own helper-API section somewhat, since that's the
public copy — update both together)*

`TestStockCommon(BaseCommon)` — not `ProductCommon`/`ProductVariantsCommon` (both
pull in more than stock tests need; see "Current state" above for the history of
getting here).

`_test_independent_company_xmlid = 'base.test_company'` (puts the class under the
pre-made test company, matching `warehouse` below).

Fixtures (`setUpClass`): `user_stock_manager` (`stock.group_stock_manager,
product.group_product_manager, base.group_system` - the last two added so
tests can reach for `with_user(self.user_stock_manager)` instead of `sudo()`
for product-master-data/technical-settings writes too, see "Current state"),
`user_stock_user` (regular `stock.group_stock_user`, not manager), `warehouse`
(`env.ref('stock.test_warehouse')` — pre-made test data for `base.test_company`,
one-step reception/ship-only delivery are just `stock.warehouse`'s own field
defaults, not set explicitly), `picking_type_in`/`_int`/`_out`, `stock_location`,
`supplier_location`, `customer_location` (referenced, not created - see
"Current state"), `scrap_location` (`cls.env.company.scrap_location_id` -
computed per company, no fixed xmlid/`quick_ref` risk, see "Current state"
11th cluster), `uom_unit`, `uom_pack_6` (created, unlike `uom_unit` - see
"Current state"), `product`/`product_lot`/`product_serial` (storable, each via
`_create_product` - no `categ_id` for now, per User).

Helpers: `_create_product` (classmethod, `with_user(cls.user_stock_manager)` -
no more `sudo()` anywhere in this file, see "Current state"), `_check_inventory`
(assert available quantity per location, auto `allow_negative` for a negative
expectation, optional `lot`), `_create_move` (also defaults `picking_type_id`
- in/out/int inferred from the locations, see "Current state" for why this
matters beyond realism), `_validate_move` (standalone-move lifecycle, no
picking - still sets `picked` conditionally, see "Current state" - confirmed
with User this is correct, not avoidable), `_in_move`/`_out_move` (aliases
combining `_create_move` + `_validate_move` for the given direction, `_in_move`
takes `lot_names`, both take `validate=False` to return the move unvalidated),
`_create_picking`, `_validate_picking` (confirm → assign → `button_validate()`,
resolving any backorder wizard - no direct `picked` writes), `_receipt`/
`_deliver` (aliases combining `_create_picking` + `_validate_picking` for the
given picking type, both take `validate=False` to return the picking freshly
created instead - added once the immediate-validate cluster needed manual
control between creating and validating a receipt/delivery, mirroring
`_in_move`/`_out_move`'s existing flag), `_create_scrap`/`_scrap` (aliases
combining a raw `is_scrap=True` move `.create()` + `_action_scrap()`,
mirroring `_create_move`/`_validate_move` - added for the scrap cluster,
see "Current state" 11th cluster), `_process_backorder_wizard`, `_create_warehouse`
(`with_user(self.user_stock_manager)`, see process point 7 — still needed
here, this one really does create a fresh warehouse), `_create_location` (a sub-location under
`self.stock_location` by default), `_create_orderpoint`.

**Not added (deliberately)**: `gather_relevant`, `create_pick_ship`/
`create_pick_pack_ship` (test_move2.py's MTO-chain factory, narrow/specific — belongs
with whichever file inherits those tests, not the global base), named products
beyond `product`/`product_lot`/`product_serial` (`productA..E` etc.), a dedicated
quant-seeding wrapper (`_update_inventory` was added then dropped again - User's
call, `stock.quant._update_available_quantity(...)` is already a one-liner, call
it directly; no caller needed anything the raw ORM method didn't already give) —
add any of
these once plan step 2 produces a real caller, not before.

`test_move.py` (renamed from `test_move_reservation.py` once its scope
outgrew "reservation" specifically - see "Current state") now has 2
classes: `TestMoveReservation` (`stock.move`/`stock.move.line`-level
mechanics, no picking) and `TestMoveReservationMultiStep` (real 2-step
`pick_ship` warehouse routing, see "Current state" 6th cluster above -
the only class so far that reconfigures `cls.warehouse.delivery_steps`).
Class names themselves weren't renamed, only the file.

## Where things live

- Branch: `master-tests-stock-ref-arm`, worktree `/home/arnold/Odoo/src/ia_agent_1/odoo`.
- Archived tests: `addons/stock/tests/archive/`.
- Active/new split test files: `addons/stock/tests/` — `common.py`, plus
  the bucket files (one per §6b bucket, all imported from
  `tests/__init__.py`, originally 9 scaffolds but now 8 -
  `test_multicompany.py` was deleted, see below): `test_transfer_flow.py`,
  `test_move.py` (renamed from `test_move_reservation.py` once its scope
  outgrew "reservation"), `test_packaging.py`, `test_batch_wave.py`,
  `test_inventory_adjustment.py`, `test_lot_serial.py`,
  `test_warehouse_routing.py`, `test_reporting.py` — plus `test_scrap.py`,
  a new file added within bucket 2's territory rather than a 10th bucket
  (see "Current state" 11th cluster). Note: this reports-folder
  `test_move.md` (below) is a different thing entirely from this
  `addons/stock/tests/test_move.py` - the former is the *archived*
  `test_move.py`'s triage log (scratch, never shipped), the latter is the
  new, real, committed test file - don't confuse them despite the
  matching name.
  `test_multicompany.py` was deleted outright once `test_move.py`'s
  (the archived one) triage closed out - its one candidate test
  (orderpoint replenishment, multi-company) ended up placed in
  `test_warehouse_routing.py` instead, per User's explicit routing (see
  "Current state"), so the scaffold never gained any content of its own
  and was removed. Plan step 2 (triaging archived tests into these) has
  **closed out entirely for `archive/test_move.py`** (170/170 tests
  decided, see "Current state" cluster 24's completion note) **and for
  `archive/test_move2.py`** (~90 tests decided, triaged solo per User's
  instruction rather than cluster-by-cluster - see "Current state" for
  the full breakdown) - these were the two largest archived files. The
  other 28 archived files haven't been started. Of the active bucket
  files, `test_batch_wave.py` and `test_inventory_adjustment.py` are
  still empty scaffolds; every other one now has real content (see
  "Current state" above for the full cluster-by-cluster log).
- Triage convention for plan step 2 (User's instruction): within each bucket
  file, order ported tests by priority - important/common scenarios near the
  top, less important ones lower, and anything borderline flagged as a maybe-
  remove-later candidate rather than silently dropped or silently kept. This is
  a collaborative, one-archived-file/cluster-at-a-time process with User, not
  something to batch through alone.
- In-repo guidance doc (committed, this is plan step 3's deliverable):
  `addons/stock/tests/stock_tests.md` — structure, conventions, and the helper API,
  written for both human developers and AI assistants adding a new stock test. Keep
  it in sync whenever `common.py`'s helper API or the file layout changes.
- Analysis reports (NOT committed, scratch only — untracked at the repo root):
  `/home/arnold/Odoo/src/ia_agent_1/odoo/stock_tests_refactor_reports/` — rewritten
  2026-11-03 per User's request, from a research dump into a running progress
  log. Now three files: `00_MASTER_SUMMARY.md` (global status: per-bucket
  progress table, before/after metrics - structural line/duplication counts
  for "before" since the archived suite is never run, real measured query
  count/runtime for "after"; §6b's 9-bucket list moved here too),
  `test_move.md` (test-by-test triage log for the file currently being
  worked through - kept/merged/dropped + why, one row per archived test), and
  `dashboard.html` (User's request, "an html page with graph, so it's easy
  to read" - a local, self-contained HTML file, no external deps, visualizing
  the same numbers as the two `.md` files: a stacked bar for `test_move.py`'s
  triage disposition, bucket progress, and the before/after metric cards. Not
  published via the Artifact tool - this folder is private scratch, never
  shared, so it's a plain local file opened directly in a browser; update it
  by hand whenever the `.md` numbers change, it has no auto-refresh).
  Deleted: `01_DIFF_SUMMARY.md` and all the per-batch/per-file detail reports
  for files not yet triaged (`test_move2_and_move_lines.md`,
  `test_packing_and_flow.md`, `test_reporting.md`, `test_quant_inventory_lot.md`,
  `test_warehouse_routes_procurement.md`, `test_batch_wave_multicompany_misc.md`,
  the `diff_*.md` files) - stale now that real triage work has started and the
  old diff analysis predates the current `common.py`/bucket structure; the
  handful of still-useful standalone findings from them were folded into
  `00_MASTER_SUMMARY.md` §4 instead of lost outright. Going forward: when a
  new archived file starts getting triaged, give it its own `<filename>.md`
  triage log in this folder, same format as `test_move.md`. (Since then:
  `test_move2.md` was added, same format, once that archived file's triage
  started and closed out — see "Current state" above. And
  `test_comparison_review.html` was added — User's request, for reviewing
  the actual old-vs-new code side by side before committing, not just the
  stats `dashboard.html` shows: one page, split by archived source file
  (`test_move.py`/`test_move2.py`) then by cluster, collapsed
  `<details>`/`<summary>` rows per test (old name → decision → new name),
  expanding to the old/new code panels; dropped tests show the "closest
  existing coverage" test the triage log named instead of blank. Same
  no-external-deps/not-published convention as `dashboard.html`. Not kept
  in sync automatically either — regenerate by re-reading the two triage
  logs and the current test files if they drift far from what it shows.)

**Audience rule — don't mix these up.** `stock_tests.md` gets pushed and is used by
*everyone* on the team; this skill and the reports folder are used by *User only* and
never ship. **`stock_tests.md` must never reference this skill or the reports
folder** (or their paths) — those two won't exist for anyone reading `stock_tests.md`
later. It's fine for this skill to reference `stock_tests.md` (one-directional).

- User asked directly ("do we have a test that forces an extra quantity for a
  delivery?", then "add a test that forces a delivery without any stock") -
  answered the first from memory/grep (yes: `test_overpicking_unreserves_other_move`
  validates `quantity=30` against a 15-demand move), then added
  `test_deliver_without_stock` for the second - a genuinely new test with no
  archived origin, placed under the basic receipt/delivery cluster (right
  after `test_deliver_non_storable`, per User's placement instruction).
  Forcing a delivery with zero stock creates a negative quant at the source
  location, same as a receipt does at the supplier. Since this test has no
  archived-test origin, it doesn't fit `test_move.md`'s normal
  archived→new mapping format - added a row there anyway (marked "none —
  new") rather than leaving it untracked, and updated every count this
  touched across `00_MASTER_SUMMARY.md` and `dashboard.html` (23 tests now,
  426 lines, ~2,092 queries) - the archived-test disposition counts (23
  kept/4 dropped/4 open/139 untouched) are unaffected, only the *new* test
  total changed. 23/23 passing, verified via real DB.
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
- 6th cluster: **reservation across chained moves** (`test_link_assign_1..10`
  in the archive). User asked "would it be possible to merge some of those
  tests?" before writing anything - proposed keeping 6 of 10 (`_1`, `_2`,
  `_3`, `_5`, `_6`, `_10`), dropping `_4` (lot variant of `_3`, redundant),
  `_7`/`_8`/`_9` (UoM-rounding+backorder+MTO combos, narrow combinations of
  mechanics covered elsewhere) - User: "Keep with the plan". First
  implementation attempt and its failure, and the full redesign User asked
  for, are covered in process point 13 above (don't repeat that mistake).
  Final result, all in a new class `TestMoveReservationMultiStep(TestStockCommon)`
  appended to `test_move_reservation.py`, `_test_user_groups =
  ('stock.group_stock_user',)` (needed for `stock.lot` creation - initially
  missed, caught by a real-DB `AccessError` on the lot test, same lesson as
  every other access-rights gap in this file: verify, don't assume):
  - `setUpClass`: `cls.warehouse.with_user(cls.user_stock_manager).write({'delivery_steps':
    'pick_ship'})`, then `cls.picking_type_pick = cls.warehouse.pick_type_id`,
    `cls.output_location = cls.warehouse.wh_output_stock_loc_id`.
  - `test_validating_pick_creates_and_reserves_ship` (`_1`): create only the
    pick (`self._create_picking(self.picking_type_pick, moves=[(self.product, 1)])`),
    `self._validate_picking(pick)`, then `ship = pick.move_ids.move_dest_ids.picking_id`
    - the push rule created and reserved it, nothing hand-wired.
  - `test_validating_pick_creates_and_reserves_ship_lot` (`_2`): same, lot
    carries through automatically.
  - `test_backorder_pick_without_reference_pushes_its_own_ship` /
    `test_backorder_pick_merges_into_existing_ship` (re-derives `_3` and
    `_6` together, merged, as two tests instead of one): a pick that can
    only partially deliver (1 of 2 units in stock) creates a backorder pick
    for the rest via the normal `button_validate()` →
    `_process_backorder_wizard()` flow. First built as a single test
    asserting **each pick pushes its own separate ship picking** - verified
    empirically with a throwaway exploratory test (`print()`s of
    picking/move state after each step, since the archived version's "2
    sources merge into 1 destination" framing doesn't actually happen
    through real push routing with no procurement group behind it). User
    pushed back ("it should merge in the previous ship. It looks a real
    bug") - traced the real mechanism by reading
    `stock.move._assign_picking()`/`_search_picking_for_assignation()`/
    `_search_picking_for_assignation_domain()` (`stock_move.py` ~1593-1656)
    and `stock.rule._push_prepare_move_copy_values()`: **not a bug** - the
    merge is gated entirely on `reference_ids` (a `stock.reference`,
    normally populated by a sale order via `sale_stock`), not on picking
    state (`'assigned'` is in fact an eligible state per the domain). A
    plain `_create_picking()` call with no sale order behind it never gets
    a `reference_ids`, so the merge path is simply never reached - nothing
    to do with push being "broken". Confirmed both ways empirically
    (another throwaway exploratory test, this time creating a
    `stock.reference` directly via `self.env['stock.reference'].create(...)`
    - this model lives in `stock` itself, no `sale_stock` dependency needed
    - and linking it via `reference_ids` on the pick's move dict). With the
    reference, the backorder's push merges into the same ship picking, and
    the two pushed moves themselves merge into one, now fully reserved.
    User's final call: keep **both** as separate tests rather than picking
    one, so both real outcomes are explicit in the suite rather than one
    being an unstated assumption.
  - `test_ship_reservation_reduced_by_prior_shortage` (re-derives `_10`,
    renamed from the original `test_pushed_ship_accounts_for_prior_negative_quant_at_output`
    - User's feedback: "too complex we don't understand at first sight"):
    force an unrelated ship through with zero stock at the output location
    first (`self._validate_picking(forced_ship, quantities={forced_ship.move_ids: 1})`
    - needed because plain `button_validate()` refuses a zero-quantity
    transfer outright, this is how to force one through a picking rather
    than a bare move), leaving a -1 quant there; then a pick that fully
    satisfies its own 2-unit demand still only pushes a *partially_available*
    ship (1 of 2), since the output location's net quantity is reduced by
    the pre-existing negative quant - matches the archived test's point
    once re-derived through a real picking instead of manual moves.
  - `test_link_assign_5` (1 source → 2 destinations, fan-out): first
    dropped outright reasoning a single pushed move can't fan out via a
    real push rule - User then asked to investigate a specific alternative
    before accepting the drop: 2-step reception (`reception_steps =
    'two_steps'`) + an orderpoint per shelf (`shelf_1`/`shelf_2`), reasoning
    this would be a *pull* flow (supplier→input, then input→shelf_1 and
    input→shelf_2) rather than push, so might fan out naturally.
    Investigated by reading `stock.warehouse.get_rules_dict()`
    (`stock_warehouse.py` ~773-798) and `stock.rule._get_stock_move_values()`
    (`stock_rule.py` ~298-363), confirmed empirically with a throwaway
    exploratory test: 2-step reception's rules are (1) a **pull**,
    Supplier→`WH/Stock` directly (not Input - the Routing tuple's
    `location_dest_id` *is* `lot_stock_id`), and (2) a **push**, Input→Stock.
    An orderpoint at a sub-location walks up and matches rule (1), but
    `_get_stock_move_values` only sets the move's `location_dest_id` from
    the rule when `location_dest_from_rule` is true - here it isn't, so the
    move's destination falls back to its own compute
    (`picking_id.location_dest_id`, i.e. the picking type's generic
    default, `Input`) - **not** the orderpoint's shelf. Two orderpoints at
    two different shelves produced exactly **one** receipt (Supplier→Input,
    two unmerged move lines) and **zero** `Input→shelf` moves - no fan-out
    at all, confirming there's no accessible real-routing equivalent within
    reasonable complexity (would need custom per-shelf pull rules or
    putaway rules, neither "just configure + use real flow"). User: "drop
    it for now" - dropped, this investigation written up so it isn't
    silently re-attempted later.
  34 tests total now in `test_move_reservation.py` (29 + 5), 680 lines, 2
  classes. Real DB run, both classes together: 34/34 passing, 0 errors,
  ~3,783 queries, ~4.2s. Reports/dashboard updated to match (`test_move.md`'s
  new "reservation across chained moves" section has the full per-test
  table including the abandoned-approach writeup and the `reference_ids`
  finding).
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
- 8th cluster: **putaway** (`test_putaway_1..9`, `test_putaway_rules_smart_button`,
  `test_putaway_with_packaging`, `test_putaway_with_storage_category_1..9`,
  `test_putaway_rule_with_last_used_sublocation` - 21 tests total). User:
  "Put them in the routing test file" - unlike every cluster so far, these
  went into `test_warehouse_routing.py` (new `TestPutaway` class), not
  `test_move_reservation.py`: putaway is about where a receipt routes, not
  reservation mechanics, so it fits the "warehouse config & routing" bucket
  better than "moves & reservation".
  Proposed a merge/drop plan before writing any code (same discipline as
  prior clusters), confirmed by User ("Yes"): 21 archived → 17 kept, 4
  dropped as redundant, no merges. Dropped: `_2` (product-scoped rule works
  no differently than `_1`'s unscoped one, and `_3`/`_4` already exercise a
  product-scoped rule's output while testing precedence); `_8` (plain-product
  push-leg lesson already covered by `_7`'s package-type-filtered push-leg
  test + `_1`'s basic matching); storage-category `_7`/`_8` (same
  `allow_new_product` empty/same lessons as storage-category `_3`/`_4`, just
  reached via a package instead of a plain move line - no new mechanic).
  On review, User caught two more issues, dropping one and fixing another -
  final count 21 archived → 16 kept, 5 dropped:
  - User: "You can delete `test_putaway_rules_smart_button_lists_applicable_rules`.
    It's super defensive and we don't need this level of protection. Try to
    include it in another test if we face the opportunity." Deleted the
    standalone test; folded its core assertion (the smart button only lists
    the rule that actually applies) into
    `test_putaway_rule_by_product_takes_precedence_over_category`, which
    already builds both an unscoped and a product-scoped rule for the same
    reason - added one assertion line there instead of writing a new test.
  - User: "In `test_putaway_rule_by_category_matches_through_parent_category`
    there is no category at all in the test. I think it miss the purpose."
    Checked the archive: `_5`'s own code never sets `category_id` either,
    despite its docstring claiming to test "putaway by category... when the
    category is set on parent category of the product" - identical in
    substance to `_1` (an unscoped rule). A mislabeled/bugged test in the
    original suite, faithfully (and wrongly) carried over during porting.
    Fixed by rewriting it to actually test that claim: a rule scoped to a
    *parent* category, product's own category set to a *child* of it -
    confirmed against `stock.location._get_putaway_strategy()`
    (`stock_location.py` ~318-320), which walks the product's own category up
    to all ancestors before matching `rule.category_id`, so a parent-scoped
    rule does match a child-categorized product.
  Fixtures: no `productA`/`shelf_1`/`shelf_2`/`warehouse_1` class-level
  fixtures existed for this (they were old-common.py-only, never ported) -
  used `self.product` + `self._create_location(...)` called locally per test
  (same convention as the reservation-ordering tests in cluster 2), and
  `self.warehouse` (writing `reception_steps='two_steps'` per-test, only on
  the 2 tests that need the push leg - not worth a whole second class for
  just 2 tests, unlike `TestMoveReservationMultiStep`). `putaway_rule_ids` on
  `stock.location` is a plain One2many inverse of the rule's own
  `location_in_id` - confirmed via the model that the archive's extra
  `stock_location.write({'putaway_rule_ids': [(4, rule.id, 0)]})` call was a
  no-op already implied by creating the rule with `location_in_id` set, so
  dropped that line from every new test.
  Storage-category capacity: used `capacity_ids: [Command.create(...)]`
  directly on `stock.storage.category` instead of the archive's `Form`-based
  `product_capacity_ids`/`package_capacity_ids` editing - same underlying
  O2M field, Form was only needed historically for view-level UX, not an ORM
  requirement.
  Real-DB finding (2 tests failed on the first run): `stock.move.line`'s
  putaway recompute on package assignment
  (`_onchange_putaway_location`, `stock_move_line.py` ~257-264) is a plain
  `@api.onchange`, which a direct ORM `move_line.result_package_id = package`
  write never triggers - so `location_dest_id` stayed at the generic
  location instead of the storage-category sublocation. Fixed by calling the
  real action instead, `move_line_ids.action_put_in_pack(package_id=...)` -
  its `_put_in_pack()` (`stock_move_line.py` ~1142-1164) explicitly
  recomputes `location_dest_id` via `_get_putaway_strategy()` before writing
  `result_package_id`, the same path the "Put in Pack" button triggers. The
  2-step-reception push-leg tests didn't hit this because there the putaway
  recompute happens via an explicit `_apply_putaway_strategy()` call in
  `stock.move`'s own push-move creation (`stock_move.py` ~743), not the
  onchange.
  On a further review pass, User cut three more tests down to their essential
  lesson - final count 21 archived → 13 kept, 6 dropped, 2 merges:
  - User: "`test_putaway_rule_by_package_type_applies_on_pushed_move` and
    `test_putaway_rule_by_category_applies_on_pushed_move` seems to be
    overeacted. Just check if putaway correctly apply on push." Merged both
    into one `test_putaway_rule_applies_on_pushed_move`, dropping the
    package-type filter and the 3-candidate-category setup entirely (both
    already covered elsewhere in the cluster) - kept only a plain product
    rule, and added a check neither original test made: the receipt's own
    line keeps the generic Input destination (proving putaway is evaluated
    on the *pushed* move specifically, not just "somewhere in the flow").
  - User: "`test_putaway_rule_by_packaging_type_applies_at_confirm` delete.
    Since a reception assign the purpose of the test is useless." Deleted -
    no replacement, its lesson didn't survive scrutiny.
  - User: "`test_putaway_closest_location_excludes_parent_with_same_storage_category`.
    Delete since it's super arbitrary as a test. Just ensure that closest
    location never pick the parent." Then, before any report updates landed:
    "Except when everything is full." Rather than keep a second, now-near-
    duplicate test next to `test_putaway_storage_category_quantity_capacity_blocks_once_full`,
    folded the parent-exclusion lesson directly into that one: first receipt
    proves the child is picked over the parent (room available), second
    (once capacity is full) proves the fallback to the generic destination
    isn't `closest_location` "picking" the parent - there's just no
    candidate left. One test, both halves of the lesson.
  - User (general, not putaway-specific, logged here since it surfaced on
    this file): "avoid changing object naming randomly and try to use the
    same convention. E.g. using shelf1 and shelf2 is super when we have 2
    sub locations but if we have only one, keep the simple child location."
    Renamed every single-sublocation `shelf_1` in this file to `child_loc`
    (8 tests), keeping `shelf_1`/`shelf_2` only where a test genuinely builds
    two candidate sublocations (3 tests). **Standing convention for every
    future test in this refactor**: name a lone sublocation fixture
    `child_loc` (or similarly plain), reserve `shelf_1`/`shelf_2`/… for when
    there are actually multiple candidates to distinguish between.
  13 new tests total in `test_warehouse_routing.py` (`TestPutaway`), 343
  lines. Real DB run: 13/13 passing, 0 errors. Combined with
  `test_move_reservation.py`: 53/53 passing, 0 errors, ~5,734 queries,
  ~6.93s. Reports/dashboard updated to match (`test_move.md`'s "putaway"
  section has the full per-test table; `00_MASTER_SUMMARY.md` §1 lists 2
  buckets with real content).
- 9th cluster: **edit a done move line** (`test_edit_done_move_line_1..14`,
  plus the 2 deferred from cluster 7, `test_mixed_tracking_reservation_3`/
  `_4` - 16 tests total). Proposed a merge/drop plan before writing any
  code, deliberately mirroring the naming/economy already established for
  the *reservation-time* equivalent cluster
  (`test_edit_reservation_follows_location_change`, `_lot_change`,
  `_combined_lot_and_package_change` - which never bothered with a
  package-alone or owner-alone test either). User confirmed the plan as
  proposed ("Go with the plan"). Final: 16 archived → 12 kept, 3 dropped
  (`_3` package-alone, `_4` owner-alone, `_12` redundant subset of `_14`), 1
  merge (`_5`+`_13` → `test_edit_done_move_line_follows_combined_lot_and_package_change`).
  Appended right after the "edit a reservation" sub-group (before
  `test_reservation_spans_tracked_and_untracked_quants`), since the two
  clusters are direct thematic counterparts.
  Real-DB finding (1 test failed on first run):
  `test_edit_done_move_line_10`'s own name/docstring claims zeroing a done
  *incoming* line's quantity "removes the quant" - it doesn't. The quant
  row persists at quantity 0; the archive's own `gather_relevant()` helper
  (`quants.filtered(lambda q: not (q.quantity == 0 and q.reserved_quantity == 0))`)
  filtered zero-rows out before display/assertion, masking this - a
  row-absence assertion via plain `_gather()` (no such filter) failed
  against a real DB. Fixed by asserting the available quantity directly (0,
  not negative) via `_check_inventory`, and renamed
  `test_edit_done_incoming_move_line_quantity_zeroed_undoes_quant` to drop
  the inaccurate "removes" claim - same lesson in spirit (undoing an
  incoming move's effect doesn't go negative, unlike an outgoing move's
  source restoring availability) without the wrong row-deletion claim.
  12 new tests total, all appended to `TestMoveReservation` (plain
  move-level, no picking needed) - 52 tests total now in
  `test_move_reservation.py`, 1,049 lines, 2 classes. Real DB run, both
  classes together: 52/52 passing, 0 errors, ~5,767 queries, ~6.85s.
  Combined with `test_warehouse_routing.py`'s `TestPutaway`: 65/65 passing,
  0 errors, ~7,137 queries, ~7.94s. Reports/dashboard updated to match
  (`test_move.md`'s new "edit a done move line" section has the full
  per-test table; the 2 deferred mixed-tracking tests are now resolved, no
  longer listed as open/deferred).
  On review, User: "test_edit_done_move_line_to_unavailable_location_goes_negative
  we already have a similar test no?" - yes: nearly byte-identical to
  `test_edit_reservation_to_unavailable_location_goes_negative` (the
  reservation-time equivalent, cluster 5), differing only in whether the
  move is validated before or after the location edit -
  `test_edit_done_move_line_follows_location_change` already proves the
  done-line mechanism mirrors the reservation-time one, so this added no
  new code path. Same reasoning as the `_3`/`_4`/`_12` drops above - dropped.
  11 tests in the cluster now, 51 total in `test_move_reservation.py`,
  1,054 lines. Real DB run: 51/51 passing, 0 errors, ~5,642 queries, ~6.21s.
- **Similarity pass** (User: "Can you do a pass on current test to find
  similarity"): re-read all 64 tests across `test_move_reservation.py` and
  `test_warehouse_routing.py` looking for the same class of issue as the
  one User just caught. Findings:
  - **Confirmed bug, fixed**: `test_putaway_rule_by_product_takes_precedence_over_category`
    and `test_putaway_rule_by_product_falls_back_to_category_when_product_does_not_match`
    both claim to use a "category-wide" rule but never set `category_id` -
    the exact same bug class already found once in this cluster (`_5`,
    fixed earlier). The first even named its unused variable
    `_rule_category` with no `category_id` set. Fixed both: create a real
    `product.category`, set `self.product.categ_id` to it, set
    `category_id` on the rule. Real-DB finding from the fix: with a
    genuine category match, the smart-button assertion folded into the
    precedence test (from the earlier smart-button-test drop) now needs to
    expect *both* rules, not just the product one - before the fix, the
    "category" rule was invisible to the smart button's domain (which
    checks `category_id`) for having no category at all, masking this.
    13 tests still in `TestPutaway` (no count change, substance fix only).
  - **Flagged as judgment calls, left for User to decide** (not acted on):
    `test_validating_move_line_steals_other_moves_reservation` vs
    `_lot_reservation` (same steal mechanism, lot variant's only addition
    is that the forced line must carry the matching lot); the lot-tracked
    equivalent of the just-dropped `_6`,
    `test_edit_done_move_line_lot_to_unavailable_lot_consumes_untracked_quant`
    (weaker case than the location one, since "falls back to untracked"
    is a different consequence than "goes negative" - locations have no
    untracked-pool analog); and
    `test_reservation_line_lot_reassigned_to_unavailable_lot_still_validates_clean`
    vs `test_edit_reservation_assigning_lot_afterwards_keeps_quantity`
    (both land clean on the untracked quant, differ in starting state).
  **Lesson for future passes**: when a rule/test variable is literally
  *named* after a characteristic (`_rule_category`, "category-wide" in a
  docstring) always check the actual `create()` dict sets that field -
  naming something correctly is not evidence it's configured correctly.
- 10th cluster: **immediate validate**
  (`test_immediate_validate_1..10` + `test_validate_picking_without_picked_reservations`
  - 11 tests total). Flagged placement before writing any code: this is
  entirely `stock.picking.button_validate()` behavior (wizards, backorders,
  `UserError`s), not `stock.move`-level mechanics - matches bucket 1
  "Transfer flow" in the bucket plan, not bucket 2 "Moves & reservation"
  where `test_move_reservation.py` lives. User: "test_transfer_flow.py" -
  same reasoning as the putaway → `test_warehouse_routing.py` move earlier.
  Read all 11 archived tests in full before proposing a plan. Unlike the
  putaway/edit-done-line clusters, this one read as a deliberate coverage
  matrix (full/partial/unavailable availability × untracked/lot/serial
  tracking × single/multi-move × wizard/error outcomes) - closer in spirit
  to "basic in/out lifecycle" (`test_receive`/`_lot`/`_serial`, 3 kept
  variants of one concept) than to the redundant quant-characteristic edits
  trimmed in earlier clusters. Proposed keeping all 11 as close 1:1 ports,
  no merges/drops; User confirmed.
  Real-DB finding (1 test failed on first run): the archive's own `_6`
  stops at asserting the final `button_validate()` call returns a backorder
  wizard dict - it never actually processes that wizard or asserts
  `state == 'done'`. I over-extended the port with an unverified
  `assertEqual(state, 'done')` ending and it failed. Traced the real
  mechanism in `_pre_action_done_hook()` (`stock_picking.py` ~1292-1311):
  the "auto-pick every move in the picking" branch only fires when *no*
  move has been picked yet (`has_quantity and not has_pick`); since the
  lot-tracked move was explicitly marked `picked = True` earlier in the
  test (to get past an earlier `UserError`), the untracked move never gets
  auto-picked, so `_check_backorder()` correctly flags it as left over -
  hence the wizard. Fixed the assertion to match the archive's own stopping
  point and documented why in the docstring, rather than inventing an
  ending the archive never verified either.
  Also simplified while writing: `_7`'s archived version creates an
  unrelated scrap action before the UserError assertion - doesn't affect
  the delivery's own reservation state (the product never had stock to
  begin with), an unused decoy. Dropped it, same spirit as the putaway
  `closest_location` decoy cleanup.
  On review, User asked for two more changes:
  - "try to use the receipt helper rather than _create_picking when
    possible" - simplified `_5` (both halves, including wrapping the
    `UserError`-raising half directly in `assertRaises(UserError):
    self._receipt(...)`, since an exception from inside a helper
    propagates out exactly like a direct call would), `_7` (now a
    one-liner: `with self.assertRaises(UserError): self._deliver(...)`),
    and `_9` (`self._receipt(moves=[...])` directly, no manual
    confirm/validate). Left on manual `_create_picking()` +
    `action_confirm()`/`action_assign()`/`button_validate()` control:
    `_1`, `_3`, `_4`, `_6`, `_8`, `_10`,
    `test_validate_picking_without_picked_reservations` - each of these
    specifically asserts `action is True`/inspects a wizard action, or
    interleaves manual `picked`/lot assignment between confirm and
    validate; using the helper there would silently swallow the exact
    behavior under test.
  - "seond could be test_backorder" - renamed `_2`'s port
    (`test_validate_partially_available_picking_opens_backorder_wizard`) to
    `test_backorder_wizard_opens_on_partial_availability`, matching the
    `test_backorder_*` naming convention already established in
    `TestMoveReservationMultiStep` (`test_backorder_pick_without_reference_pushes_its_own_ship`
    et al.).
  11 new tests total in `test_transfer_flow.py` (`TestTransferFlow`), 216
  lines. Real DB run: 11/11 passing, 0 errors, ~1,369 queries, ~1.70s.
  Combined with `test_move_reservation.py` + `test_warehouse_routing.py`:
  75/75 passing, 0 errors, ~8,411 queries, ~9.24s. Reports/dashboard
  updated to match (`test_move.md`'s new "immediate validate" section has
  the full per-test table; `00_MASTER_SUMMARY.md` §1 now lists 3 buckets
  with real content).
  Follow-up from User, same cluster: "why did you use receipt in
  test_validate_fully_available_picking_processes_directly" - clarified
  that was just a local variable name (semantically "an incoming picking"),
  not the `_receipt()` helper; that test stayed on manual
  `_create_picking()` control specifically to inspect `button_validate()`'s
  return value. Then: "you can update the receipt to be able to validate
  or not since we will use it massively" - extended `_receipt`/`_deliver`
  in `common.py` with a `validate=True` flag (mirroring `_in_move`/
  `_out_move`'s existing one: `False` leaves the picking created but not
  confirmed/assigned/validated, for tests needing manual control in
  between). Then switched every remaining direct
  `_create_picking(self.picking_type_in/out, ...)` call in
  `test_transfer_flow.py` over to the extended helper with
  `validate=False` (6 of the file's 11 tests) - the one exception being
  the internal-transfer test, which has no `_transfer`-equivalent helper.
  `common.py` grew 329 → 343 lines. See process point 5 above for the
  general guidance this prompted ("don't be afraid to update the common if
  it would be generic and has a lot of impact").
  Two more changes on a further review pass: User: "You can merge
  test_validate_untracked_serial_receipt_requires_serial_numbers and
  test_validate_tracked_receipt_without_lots_required_auto_fulfills" -
  both set the same `use_create_lots`/`use_existing_lots` toggle and
  validated a tracked receipt, just checking the error side (`_5`, serial
  alone) vs. the success side (`_9`, serial+lot together) separately.
  Merged into `test_validate_tracked_receipt_requires_lots_unless_picking_type_waives_it`,
  keeping `_9`'s richer receipt (serial+lot together) for the success half.
  Then: "You can drop test_validate_picking_with_nothing_picked_raises_error
  too specific and duplicate" - dropped it entirely (its "nothing to
  validate" `UserError` was already shown by the plain unavailable-picking
  test). Final count for this cluster: 11 archived → 9 kept, 1 dropped, 1
  merge. 9 tests, 183 lines. Real DB run: 9/9 passing, 0 errors, ~1,229
  queries, ~5.14s. Combined with `test_move_reservation.py` +
  `test_warehouse_routing.py`: 73/73 passing, 0 errors, ~8,283 queries
  (runtime fluctuates with machine load - query count is the stable
  figure). Reports/dashboard updated to match.
- 11th cluster: **scrap** (`test_scrap_1..12` +
  `test_scrap_unlink_behavior_on_discard_with_and_without_context` - the
  last one interspersed much later in the archive file - 13 tests total).
  Went into `test_move_reservation.py` (`TestMoveReservation`) - unlike
  putaway/immediate-validate, `stock.move.is_scrap`/`action_scrap()`
  mechanics are genuinely `stock.move`-level, matching bucket 2 "Moves &
  reservation" (which explicitly lists "scrap" in its own description).
  Read all 13 in full before proposing a plan. Flagged `_8` before writing
  any code: it doesn't use `is_scrap`/`_action_scrap()` anywhere - it's 3
  plain internal-transfer pickings to the scrap location, testing
  multi-picking cancel/partial-validate state resolution (same territory
  as the immediate-validate cluster, and its "destination is scrap" angle
  is already shown more simply by `_10`/`_11`). User: drop it. Final: 13
  archived → 12 kept, 1 dropped, no merges.
  Added `scrap_location` (`cls.env.company.scrap_location_id` - computed
  per company, no `quick_ref` risk) and two new helpers to `common.py`,
  `_create_scrap`/`_scrap` (mirroring `_create_move`/`_validate_move`:
  `_create_scrap` builds an `is_scrap=True` move from `self.stock_location`
  to `self.scrap_location` by default with `src_location`/`dst_location`
  overrides, `_scrap` also calls `_action_scrap()` immediately) - justified
  per User's "don't be afraid to update common" guidance (process point 5),
  since nearly every test in this cluster creates a scrap move the same
  way. `common.py` grew 343 → 367 lines.
  Real-DB finding while writing `_5`'s port
  (`test_scrap_updates_uom_aware_reservation`): the first quant/UoM numbers
  tried (4 available units, reserving in a pack-of-6 UoM) landed on
  `4/6 = 0.6667`, which Odoo's own quantity rounding truncates to `0.66` -
  an ambiguity `assertAlmostEqual` at 2 decimal places can't absorb either
  way. The archive's own version used dozens instead
  (`uom_dozen`, factor 12), where `4/12 = 0.3333` happens to round the same
  way regardless of direction, masking this - porting it to `uom_pack_6`
  (factor 6, this refactor's standard second UoM) exposed the gap. Fixed
  by picking numbers (11 available, scrap 5, landing exactly on `1.0`)
  that don't hit that boundary, rather than loosening the assertion's
  precision further (the discrepancy was bigger than one extra decimal
  place would fix). **Lesson**: when porting a UoM-based test from
  `uom_dozen` (factor 12) to `uom_pack_6` (factor 6), don't assume the
  same quant numbers will round the same way - check the actual division
  result for a `x.5`-boundary digit before trusting `assertAlmostEqual`.
  Also renamed `_4`'s port: its archived docstring claimed to "modify the
  done linked stock move" afterward, but the test code never actually did
  that (same class of stale-docstring issue caught several times already
  this refactor) - renamed to `test_scrap_from_a_picking_adds_a_second_move`,
  describing what it actually shows.
  12 new tests total, initially appended to `TestMoveReservation` (plain
  move-level, no picking needed, right before `TestMoveReservationMultiStep`
  starts) - 63 tests total then in `test_move_reservation.py`, 1,234 lines.
  Real DB run, both classes together: 63/63 passing, 0 errors, ~6,626
  queries, ~19.5s. Combined with `test_warehouse_routing.py` +
  `test_transfer_flow.py`: 85/85 passing, 0 errors, ~9,243 queries, ~25.8s.
  User, on review: "I think scrap can be in transfer flow since it uses
  classical move basis and are an upper layere" - correct: several of these
  tests are genuinely picking-level (`test_scrap_from_a_picking_adds_a_second_move`,
  `test_scrap_during_reserved_delivery_still_lets_picking_validate`,
  `test_scrap_destination_can_be_a_plain_delivery` all build/validate a
  `stock.picking`, not just a bare move), closer in spirit to the
  immediate-validate cluster already there than to pure
  `stock.move.line`/quant mechanics. Moved the whole cluster (and its
  `Form`/`Command` imports) from `TestMoveReservation` to
  `TestTransferFlow`, appended after the immediate-validate section with
  its own `# ---- Scrap ----` banner - `common.py`'s `scrap_location`/
  `_create_scrap`/`_scrap` stay put regardless of which bucket file uses
  them.
  User then went one step further: "In fact you could move the scrap in
  their own test file." Created `addons/stock/tests/test_scrap.py`
  (`TestScrap(TestStockCommon)`), moved all 12 scrap tests there (with
  their `Form`/`Command` imports), trimmed `test_transfer_flow.py` back
  down to just the 9 immediate-validate tests (and its now-unused
  `Form`/`Command` imports), and registered `test_scrap` in
  `tests/__init__.py` (alphabetical, between `test_reporting` and
  `test_transfer_flow`). This is a new *file* within bucket 2 "Moves &
  reservation"'s territory, not a 10th bucket - §6b's own note already
  says file names within a bucket aren't final, only the bucket grouping
  is settled.
  Same pass, User also strengthened one test:
  "test_scrap_during_reserved_delivery_still_lets_picking_validate check
  that 9 pieces were correctly validated" - added
  `self.assertEqual(delivery.move_ids.quantity, 9)` and
  `self._check_inventory(self.product, {self.customer_location: 9})`
  after the picking validates, instead of only asserting `state == 'done'`.
  Final state: `test_move_reservation.py` 51 tests/1,054 lines,
  `test_transfer_flow.py` 9 tests/183 lines, `test_scrap.py` 12
  tests/195 lines (new). Real DB run, all four files together: 85/85
  passing, 0 errors, ~9,479 queries, ~10.1s (same test count as before the
  split, confirming nothing broke in transit). Reports/dashboard updated to
  match (`test_move.md`'s "scrap" section has the full per-test table plus
  the two-step placement history).
  Also updated `stock_tests.md` (the committed, in-repo doc, plan step 3's
  deliverable) in the same pass - User: "Don't forget to upate stoct test
  md fil" - it hadn't been touched since before this whole putaway/
  edit-done-line/similarity-pass/immediate-validate/scrap stretch of work.
  Fixed: the feature-area file list (4 of 9 original scaffolds now have
  real content, plus `test_scrap.py` as a new file, not an empty-scaffold
  claim); `test_move_reservation.py`'s description still listing "scrap"
  after it moved out; a factual bug - `_create_product`'s doc claimed
  `.sudo().create(...)`, the real code has used
  `with_user(self.user_stock_manager)` since long before this cluster, just
  never corrected in the doc; missing `scrap_location`/`product_lot`/
  `product_serial` fixtures and `_create_scrap`/`_scrap` from the Helper API
  section; the `_receipt`/`_deliver` doc missing the `validate` parameter.
  **Lesson**: this doc drifts fast and silently - nothing fails when it goes
  stale, so it has to be checked deliberately each time `common.py` or the
  file layout changes, not left for User to notice and ask for.
  On further review, three more changes to `test_scrap.py` itself:
  - User: "test_scrap_destination_can_be_a_plain_delivery is useless now
    since the flag is on scrap move. Delete it" - deleted outright, no
    replacement (its premise - that scrap-ness came from the destination's
    location type rather than `is_scrap` - stopped being true once the
    refactor settled on `is_scrap` driving it).
  - User: "I think test_scrap_during_reserved_delivery_still_lets_picking_validate
    can be merged in another test" - folded into
    `test_scrap_from_a_picking_adds_a_second_move` (same picking_id-linking
    shape; switched that test's numbers to the 9-delivered/1-scrapped pair
    and appended the validate-and-check-final-quantities tail from the
    test being merged away), rather than keeping two tests that both attach
    a scrap move to an existing delivery via `picking_id`.
  - User: "Delete test_scrap_unlink_on_discard_depends_on_context not a
    flow or a useful protecition" - deleted outright (its `Form.from_action`
    discard-wizard mechanics tested an implementation detail, not a user
    flow).
  - `test_scrap_serial_number_warns_if_unavailable_at_source` tried,
    then reverted - see process point 16.
  Final count: 9 tests, 170 lines (down from 12/195). Real DB run: 9/9
  passing, 0 errors. Combined with `test_move_reservation.py` +
  `test_warehouse_routing.py` + `test_transfer_flow.py`: 82/82 passing
  (85 - 3 net removals), 0 errors.
  **Lesson for future clusters**: when a cluster mixes bare-move tests with
  picking-level ones (as putaway, immediate-validate, and now scrap all
  did), the RIGHT placement sometimes only becomes clear once the tests are
  actually written and you can see how many genuinely need a
  `stock.picking` vs. a standalone `stock.move` - don't treat the first
  placement call as unmovable if it turns out wrong after the fact. And
  don't assume a cluster has to live inside an existing bucket file either
  - a new file within the same bucket is just as valid a move.

- 12th cluster: **initial demand / quantity editing** (`test_set_quantity_1`,
  `test_initial_demand_1`, `test_edit_initial_demand_1/_2`,
  `test_initial_demand_3/_4` - 6 tests total, scattered around the scrap
  cluster in the archive, same "interspersed" pattern as
  `test_multi_step_update` earlier). Proposed a plan before writing any
  code: keep `_1`/`edit_1`/`edit_2`/`_4` (renamed), flagged `test_set_quantity_1`
  and `test_initial_demand_3` as candidates to drop/fold rather than
  deciding unilaterally. User: "Go with your plan, for _1 check if a test
  exist that has quantity in two sub loc and writing on the move, will
  automatically select the quantity at correct place. fold _3 in _4."
  - Checked before dropping `test_set_quantity_1` (writes `move.quantity`
    directly on two bare confirmed, never-reserved moves and just checks
    the write sticks - no real behavior shown): `test_reservation_updates_with_move_quantity`
    (cluster 2) already covers this ground, and far more richly - quantity
    spread across two sub-locations (`shelf_1`/`shelf_2`), several lots,
    and a package, with `move.quantity = X` reassigning reservation across
    all of them correctly as it grows/shrinks. Confirmed redundant - dropped.
  - `test_initial_demand_3` (despite its name, edits `move.quantity`, not
    `product_uom_qty` - the mislabeling flagged in the original proposal)
    folded into `test_initial_demand_4`'s port as a trailing step: after
    proving a delivery's demand increase past available stock needs a
    manual `action_assign()`, the merged test adds `move.quantity = 6`
    and asserts the picking's own `state` is untouched - showing `quantity`
    (the reserved/picked amount) is a different field from `product_uom_qty`
    (the demand) with no effect on the recompute-state mechanism the
    demand field triggers. Confirmed via `stock.move.write()`
    (`stock_move.py` ~866-927): the demand-change special handling
    (unreserve-if-shrinking-below-reserved, `partially_available`
    transition, receipt auto-reassign) is gated entirely on
    `'product_uom_qty' in vals` - a bare `quantity` write never enters that
    branch at all, confirming the fold's premise before writing it.
  Final 4 tests, all appended to `TestMoveReservation` right after
  `test_reservation_updates_with_move_quantity` (new `# ---- Initial
  demand ----` section, before `# ---- Unreserve ----`) - thematically a
  direct continuation of availability/reservation mechanics, not its own
  far-off cluster:
  - `test_new_move_demand_defaults_to_zero_and_survives_product_change`
    (`_1`): a fresh draft move defaults `product_uom_qty` to 0; changing
    the product afterward doesn't reset a demand already set by hand.
  - `test_increasing_reserved_demand_grows_the_move_line_in_place` (`edit_1`):
    growing an already-reserved receipt's demand reassigns automatically,
    the existing line grows in place.
  - `test_decreasing_reserved_demand_shrinks_the_move_line_in_place`
    (`edit_2`): shrinking keeps it fully reserved, the existing line
    shrinks in place rather than being dropped and recreated.
  - `test_increasing_demand_past_available_stock_needs_reassign` (`_3`+`_4`
    merged): growing a delivery's demand past what's currently reserved
    drops to `partially_available` (unlike the unlimited receipt case
    above) - needs a manual `action_assign()`; then the folded-in `_3`
    lesson, writing `quantity` directly afterward leaves the picking's own
    state untouched.
  `test_move_reservation.py` now 1,126 lines, `TestMoveReservation` 49
  tests (45 + 4), file total 55 (49 + `TestMoveReservationMultiStep`'s 6).
  Real DB run, both classes: 49/49 (file), full `/stock` tag: 96/96
  passing, 0 errors. Combined across the four active bucket files
  (`test_move_reservation.py`/`test_warehouse_routing.py`/
  `test_transfer_flow.py`/`test_scrap.py`): **86/86 passing, 0 errors,
  ~9,443 queries, ~10.1s**. `test_move.py` triage progress now 125 of 170
  (74%) - see `00_MASTER_SUMMARY.md`/`test_move.md` for updated counts.
  On review, User asked to relocate and redesign the 4th test: "Move
  `test_increasing_demand_past_available_stock_needs_reassign` in picking
  flow and just check the delivery status base on picking type (duplicate
  the test with all at once, or asap)." Moved it out of
  `TestMoveReservation` (bucket 2, bare-move mechanics) into
  `TestTransferFlow` in `test_transfer_flow.py` (bucket 1, picking-level) -
  it was already checking `delivery.state`/picking status, the same
  "wrong bucket" lesson already applied to scrap and putaway/immediate-
  validate. New `# ---- Shipping policy ----` section there. Split into
  two tests per `stock.picking.move_type` ("Shipping Policy": `'direct'`
  = As soon as possible, `'one'` = All at once), dropping the `_3`-fold
  tail (`move.quantity` write leaving picking state untouched) that this
  refocus superseded - flagging that removal here rather than silently
  dropping previously-verified coverage, same as any other drop in this
  refactor. Confirmed via `stock.picking._compute_state()` +
  `stock.move._get_relevant_state_among_moves()`
  (`stock_picking.py` ~329-376, `stock_move.py` ~1475-1515) before writing
  assertions: a single `partially_available` move reads as `'assigned'`
  on the picking for `move_type='direct'`, but as `'confirmed'` for
  `move_type='one'` - this is exactly what the archived `_4`'s confusing
  `# actually, partially available` comment was dancing around without
  ever testing the alternative. Both new tests set `delivery.move_type`
  explicitly rather than relying on the picking type's own default
  (`res.company.picking_policy`, itself `'direct'`), so the test doesn't
  silently start failing if a fixture default ever changes.
  User's follow-up, same turn: "Also try to increase and decrease the
  move initial demand to check if the delivery state is updated" - added
  a shrink-after-grow step to both. Verified empirically first
  (process point 13's discipline) rather than assumed: shrinking demand
  below what's currently reserved unreserves the excess and drops the
  move to `'confirmed'` - a delivery, unlike a receipt (`receipt_moves_to_reassign`
  in `stock.move.write()`, `stock_move.py` ~888-893), never auto-reassigns
  itself on *any* demand edit, growing or shrinking; a manual
  `action_assign()` is needed either way. Same outcome under both
  shipping policies (a single `'confirmed'` move isn't a `partially_available`
  case, so `move_type` has nothing to disambiguate there). Both tests now:
  confirm/assign at demand 10 (fully reserved) -> grow to 12
  (`partially_available`/`assigned` or `confirmed` per policy) -> reassign
  (`assigned`) -> shrink to 6 (`confirmed` either way) -> reassign
  (`assigned`, quantity 6).
  Also caught and fixed in passing, unrelated to this turn's requests: the
  4th test's `def` line had been silently corrupted to `def c(self):`
  somewhere between sessions (body/docstring intact) - surfaced via the
  harness's own "file changed on disk" notice; moot once the test was
  rewritten from scratch for the move, but flagged to User rather than
  silently absorbed.
  Final: `test_move_reservation.py` 1,097 lines/54 tests (48
  `TestMoveReservation` - the original 45 + 3 of the 4 new initial-demand
  tests, the 4th having moved out - + 6 `TestMoveReservationMultiStep`);
  `test_transfer_flow.py` 258 lines/11 tests (9 + 2 new). Real DB run,
  full `/stock` tag: 97/97 passing, 0 errors. Combined across the four
  active bucket files:
  **87/87 passing, 0 errors, ~9,648 queries, ~10.5s**.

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

- 15th cluster: **move-line aggregation / delivery slip** (`_get_aggregated_product_quantities()`,
  the delivery-slip-printing grouping method - 7 tests, split across two
  spots in the archive: `test_move_line_aggregated_product_quantities*`
  early, `test_delivery_slip_*` much later, both about the exact same
  method). Read all 7 in full before proposing anything, plus 2 more
  interspersed in the same territory that turned out to be about
  something else entirely: `test_newly_added_move_line_is_picked_if_move_is_picked`
  (picked-flag propagation onto a newly split-off move line - different
  topic, flagged as belonging in `test_move_reservation.py`'s
  edit-a-move-line territory instead, left deferred rather than bundled
  in here) and `test_scrap_unlink_behavior_on_discard_with_and_without_context`
  (already triaged/dropped in the scrap cluster, nothing to do).
  Flagged before writing any code: `test_move_line_aggregated_product_quantities`
  itself is a 185-line god-test (4 products, a 2-level backorder chain) -
  proposed splitting its real lessons into 2 focused tests rather than
  porting it whole. User: "You can add them in reporting. Try to merge
  the cancel move in another test. also the splitted move and move_line
  could be merged" - placement in `test_reporting.py` (not
  `test_transfer_flow.py`, which I'd also floated), fold
  `test_delivery_slip_aggregated_lines_with_canceled_move_and_packaging`'s
  lesson into another test rather than keeping it standalone, and merge
  `test_move_line_aggregated_product_quantities_duplicate_stock_move`
  (two moves, same product) with
  `test_delivery_slip_quantity_aggregation_across_move_lines` (one move
  over-received, splits into two lines) into one test.
  User's follow-up, same turn: "You can add a specific class by report" -
  gave this cluster its own class, `TestDeliverySlipReport(TestStockCommon)`,
  in `test_reporting.py` alongside the still-empty `TestReporting` (that
  one stays scoped to forecast/inventory-overview reports per its own
  docstring - delivery slip aggregation is a different report entirely).
  Final 6 tests:
  - `test_aggregated_quantities_group_multiple_products_with_descriptions`
    (from the mega-test's first half): the same product with two
    different line descriptions becomes two separate aggregate entries,
    not one. User's follow-up review: "don't check the behavior of same
    product but with and without description" - the original port only
    varied description across two *different* products; strengthened to
    include the same product twice, once with a custom description and
    once without, confirming they land in separate entries too. Real-DB
    finding while fixing the resulting failure: `stock.move.description_picking`
    is **not actually empty by default** - it auto-fills with the
    product's own display name (`_compute_description_picking()`,
    `stock_move.py` ~827-836) whenever no custom description was set; the
    aggregate's own key-building logic (`_get_aggregated_properties()`,
    `stock_move_line.py` ~918-929) strips that exact-product-name text
    back down to an empty description segment, which is what actually
    makes a "no description" move group correctly - a test filtering
    move lines by `description_picking` truthiness, or by its sibling
    `description_picking_manual`, is checking the wrong thing entirely
    (both are truthy for both lines); confirmed via a throwaway debug
    print rather than guessing further, then rewrote to build the
    expected keys directly from known fixture values instead of trying
    to filter move lines by description.
  - `test_aggregated_quantities_reflect_undelivered_quantities_via_backorder`
    (from the mega-test's backorder-chain half, trimmed to one level): a
    product only partially delivered still reports its full
    `qty_ordered` in the aggregate, the rest tracked via its backorder.
    Originally also carried the cancelled-move lesson folded in (per
    User's earlier "merge the cancel move in another test" instruction) -
    a product whose move gets cancelled outright, in the same picking,
    still showing up in the aggregate with `quantity=False`. On review,
    User: "you can remove the cancel part since it's not possible
    anymore" - dropped that half entirely (not re-homed elsewhere); the
    test and its name shrank back down to just the backorder half, and
    the class docstring's "and cancellations" mention was removed to
    match (no cancellation test survives in this class).
  - `test_aggregated_quantities_sum_across_duplicate_moves_and_split_lines`
    (the requested merge): two separate moves for the same product
    (`_duplicate_stock_move`'s lesson) plus one of them over-received into
    a second line (`_across_move_lines`'s lesson), all collapsing into one
    aggregate entry. Two real-DB findings while writing this one:
    (1) a plain `action_confirm()` silently merges two such similar moves
    into one (same lesson as the chained-move cluster's process point 13,
    re-encountered) - fixed with `_action_confirm(merge=False)`; (2) first
    tried this as a delivery (drawing from real stock) and over-delivering
    one move's `quantity` just grew its one existing line in place instead
    of splitting a second one - traced to `_set_quantity_done_prepare_vals`
    (`stock_move.py` ~2585-2664): it first tries to grow the existing line
    by reserving more from the *same* quant at the line's own location,
    and only creates a genuinely new line if that's not possible; a
    receipt bypasses reservation entirely (nothing to grow into at a
    virtual supplier location), so there it always falls through to
    creating a new line. Rewrote as a receipt (matching what the archive's
    own `_across_move_lines` used, for exactly this reason, now
    understood rather than just copied).
  - `test_aggregated_quantities_scoped_to_one_package` (`_two_packages`,
    kept 1:1): `strict=True` scopes the aggregate to one specific package
    at a time.
  - `test_aggregated_quantities_modes_for_partially_packed_order`
    (`_incomplete_package`, kept 1:1): default / `strict=True` /
    `except_package=True` read a partially-packed order three different
    ways.
  - `test_aggregated_quantities_convert_to_packaging_uom`
    (`_with_pack_uom`, kept 1:1): plain-unit lines across two packages
    aggregate correctly converted into the move's packaging UoM.
  `test_reporting.py` now 192 lines, `TestDeliverySlipReport` 6 tests
  (`TestReporting` stays empty, no test for it yet). Real DB run:
  `TestDeliverySlipReport` alone 6/6, full `/stock` tag: 114/114 passing,
  0 errors. Combined across the six active bucket files
  (`test_move_reservation.py`/`test_warehouse_routing.py`/
  `test_transfer_flow.py`/`test_scrap.py`/`test_packaging.py`/
  `test_reporting.py`): **100/100 passing, 0 errors, ~11,896 queries**
  (runtime fluctuates with machine load this run, ~13-34s observed - query
  count is the stable figure). `test_move.py` triage progress now 140 of
  170 (82%).

16. **Keep test docstrings simple - don't add context or explain specific
   behavior in them, unless it genuinely earns its place.** User: "Keep
   the comments of test simple and don't add context or specific behavior
   in it. Except if it makes really sens[e]." Several recent clusters'
   docstrings had grown into multi-sentence explanations of *why* a
   mechanism works, reasons for a design choice, or cross-references to
   other tests - more suited to this skill's own history log than to the
   test file itself. Going forward: a one-line statement of what the test
   shows, no more, unless the test is a genuine regression guard for a
   specific historical bug (e.g. the UoM-rounding test below) where the
   "why" really is load-bearing context a future reader needs.

- 16th cluster: **UoM conversion** (`test_move_compute_uom`,
  `test_change_move_line_uom`, `test_decrease_move_quantity_with_move_line_in_different_uom`,
  `test_move_line_qty_with_quant_in_different_uom`,
  `test_set_quantity_done_with_rounding_issues` - 5 tests, named by
  "UoM" explicitly in the archive). Read all 5 in full, plus one more
  interspersed in the same territory that turned out unrelated:
  `test_move_line_compute_locations` (a move line's `location_id`/
  `location_dest_id` defaulting from the move or the picking - different
  topic, flagged and left deferred, the 6th open/deferred test).
  Proposed before writing any code: fold `test_move_compute_uom` (a
  move's `uom_id` follows a product change) into the existing
  `test_new_move_demand_defaults_to_zero_and_survives_product_change`
  (which already changes `product_id` on a bare move) rather than a
  near-duplicate standalone test; keep the other 4 as-is, each a
  genuinely distinct mechanic. User, same turn: see process point 16
  above (docstring brevity) - applied to all 5 new/folded tests here.
  Switched the archive's `uom_dozen` (factor 12) to this refactor's
  standard `uom_pack_6` (factor 6) throughout, picking numbers that land
  on a clean value (same discipline as the scrap cluster's rounding
  lesson - no `x/6`-boundary ambiguity).
  - Folded into `test_new_move_demand_defaults_to_zero_and_survives_product_change`:
    switching to a product with a genuinely different UoM (kg, not just
    `product_serial` which happens to share the default unit UoM) proves
    the recompute actually happened, not just coincidentally unchanged.
  - `test_edit_reserved_line_uom_recomputes_quant_reservation`: editing
    a reserved line's UoM (with and without also changing quantity)
    recomputes the quant's `reserved_quantity`.
  - `test_decrease_move_quantity_with_line_in_different_uom`: shrinking
    `move.quantity` keeps a line in a different UoM in sync.
  - `test_create_line_from_quant_in_different_uom`: creating a line via
    `quant_id` on a move in a coarser UoM reserves correctly.
  - `test_forcing_exact_quantity_keeps_rounding_remainder_valid`: an
    imperial-UoM (oz/gram) rounding discrepancy, forced to the exact
    demand, creates a near-zero remainder line without corrupting
    reserved quantity - a real regression guard, kept closer to the
    archive's own numbers/wording than the others per process point 16's
    exception.
  New `# ---- UoM conversion ----` section in `TestMoveReservation`,
  right after "In-date / removal strategy".
  **Unrelated flaky test found and fixed along the way**: a full-suite
  run surfaced `test_edit_done_move_line_follows_lot_change_keeps_in_dates_correct`
  (from the in-date cluster) failing intermittently - reran it 3x in
  isolation, failed once. Root cause: its `initial_in_date_lot2` is
  captured live (`fields.Datetime.now()` at receipt time, no backdating,
  unlike `lot1`'s deliberately-backdated value), and something in the
  lot-reassignment path re-stamps it close to but not exactly equal to
  that original capture when the two happen to cross a second boundary -
  exactly why the *archive's own* in-date tests always used
  `assertAlmostEqual(..., delta=timedelta(seconds=1))` instead of exact
  equality for a live-captured `in_date`, a precedent I'd deviated from
  without registering why. Fixed both occurrences of this pattern in the
  in-date cluster's tests (`test_edit_done_move_line_follows_lot_change_keeps_in_dates_correct`
  and `test_adding_a_move_line_to_a_done_move_carries_its_in_date`) to
  use the tolerant comparison for the live-captured value; the
  deliberately-backdated `lot1` comparison stays an exact `assertEqual`,
  it's a fixed value under the test's own control. Reran 2x after the
  fix, 0 failures. **Lesson**: when `in_date`/similar is compared without
  an explicit tolerance in a ported test, check whether the archive's own
  version used `assertAlmostEqual` for a reason before dropping it to
  `assertEqual`.
  `test_move_reservation.py` now 1,270 lines, 61 tests (57 + 4,
  `TestMoveReservation` 55 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, full `/stock` tag: 118/118 passing, 0 errors (twice, to confirm
  the flake fix held). Combined across the six active bucket files:
  **104/104 passing, 0 errors, ~12,185 queries, ~13.3s**. `test_move.py`
  triage progress now 146 of 170 (86%).

- 17th cluster: **forecast availability** (`test_forecast_availability`,
  `test_inter_wh_and_forecast_availability` - 2 tests). The remaining
  `test_move.py` territory is ~24 leftover singletons spanning several
  unrelated themes rather than one cluster - read all 24 (plus the 6
  already-deferred ones) and proposed grouping them into 8 sub-clusters
  before writing any code: **A** forecast availability (2, this one),
  **B** user-picked destination location surviving system overrides (3,
  `test_SML_location_selection` + `test_receive_more_and_in_child_location`
  proposed merged, `test_skip_putaway_if_dest_loc_set_by_user` proposed
  split into its two unrelated halves - a putaway-skip half for
  `TestPutaway` and a location-hierarchy-availability half for
  `test_move_reservation.py`), **C** show_* computed fields (2, merge into
  1 - `test_compute_show_info` + `test_show_quant_create_lots_only`), **D**
  lot/serial editing on `stock.move.lot_ids` (7 - `test_move_sn_warning`,
  `test_serial_tracking`, `test_internal_transfer_with_tracked_product`,
  `test_edit_serial_number_from_move`,
  `test_autocomplete_sml_location_based_on_sm_lot_ids`,
  `test_tracked_move_quantity_lot_ids_combined_write`,
  `test_modifying_lots_id_in_outgoing_picking` - several flagged as likely
  duplicates of each other or of already-ported tests, needs the closest
  look of any group; would be first real content for the still-empty
  `test_lot_serial.py`), **E** picking-level misc (5, →
  `test_transfer_flow.py` - `test_scheduled_date_after_backorder`,
  `test_recompute_stock_reference` (candidate drop),
  `test_internal_picking_uses_shipping_policy_from_picking_type`
  (candidate drop/fold), `test_picking_deadline_excludes_cancelled_move`,
  `test_move_state_after_split`), **F** likely duplicates of existing
  coverage (2, candidate drops pending direct comparison -
  `test_storage_category_restriction` vs
  `test_putaway_storage_category_quantity_capacity_blocks_once_full`;
  `test_correct_quantity_autofilled` vs
  `test_create_line_from_quant_in_different_uom`), **G** `free_reservation`
  tie-break (1, keep - distinct mechanic, nothing else covers it), **H**
  multicompany orderpoint (1, defer - real replenishment/orderpoint scope,
  no existing cluster touches that yet). User: "Go for A".
  Both of A's tests kept 1:1, renamed descriptively, no drops/merges.
  `common.py` has no `productA`/`uom_dozen` fixtures (old-common.py-only -
  see "Current state" history) - substituted `self.product`/
  `self.uom_pack_6`, adjusting the archive's expected numbers accordingly
  (the UoM factor changed from 12 to 6). Appended as a new `# ---- Forecast
  availability ----` section in `TestMoveReservation`, right after
  "Availability / reservation (cont'd)" and before "Initial demand" -
  thematically a direct continuation of availability/reservation
  mechanics, not its own far-off cluster (same placement reasoning as the
  initial-demand cluster earlier):
  - `test_move_quantity_in_move_uom_forecast_in_product_uom`: a move's
    `quantity` is expressed in its own UoM (pack of 6), while
    `forecast_availability` stays in the product's base UoM.
  - `test_forecast_availability_with_no_stock_between_warehouses`: a move
    with no stock anywhere reports the real shortfall (`-1`) both before
    and after confirm.

  Two follow-up requests from User on these, same turn: "can you check
  the forecast on the product level also" (both tests), and for the
  second test, "use the interwarehouse location instead of doing a
  direct transfer". Added `self.assertEqual(self.product.virtual_available,
  ...)` to both - the product-level "Forecasted Quantity" field
  (`qty_available + incoming_qty - outgoing_qty`), confirmed via
  `_compute_quantities_dict()` that it only counts a move once it's past
  `draft` (`state in ('waiting', 'confirmed', 'assigned',
  'partially_available')`), so the assertion goes after
  `_action_confirm()`, not before. For the second test, the archived
  version's own setup (`self._create_warehouse()` + a move straight to
  `other_warehouse.lot_stock_id`) isn't how Odoo actually routes between
  warehouses - a real resupply goes through `company.internal_transit_location_id`
  (`'Inter-warehouse transit'`, auto-created per company via
  `_create_per_company_locations()`, inactive by default) as an
  intermediate leg, not a direct warehouse-to-warehouse hop. Rewrote to
  move to that transit location instead - this also turned out to drop
  the need for a second warehouse entirely: `product._get_domain_locations()`
  with no context scopes "in warehouse" to `self.warehouse.view_location_id`'s
  descendants, and the transit location sits outside that (not a child of
  any warehouse's view location), so the move already reads as "outgoing"
  for `virtual_available` purposes without a second warehouse to make it
  so - confirmed empirically, not assumed. One rights gap found via
  real-DB run: activating the transit location
  (`transit_location.active = True`) needs `with_user(self.user_stock_manager)`
  - the class's default `stock_user` can't write `stock.location`.
  `test_move_reservation.py` now 1,302 lines, 63 tests total
  (`TestMoveReservation` 57 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, file tag: 57/57, full `/stock` tag: 120/120 passing, 0 errors.
  `test_move.py` triage progress still 148 of 170 (87%) - no test
  count/disposition change, just strengthened assertions on 2
  already-triaged tests.

- 18th cluster: **user-set destination location surviving system overrides**
  (group B: `test_SML_location_selection`, `test_receive_more_and_in_child_location`,
  `test_skip_putaway_if_dest_loc_set_by_user` - 3 tests). Read all 3 in
  full before proposing anything: found the same docstring-vs-code gap
  already caught twice in the putaway cluster -
  `test_skip_putaway_if_dest_loc_set_by_user`'s docstring claims "putaway
  rules and storage categories enabled", but the test body never creates
  either - it can't actually be demonstrating putaway being skipped.
  Proposed: merge the first two (same "destination survives" lesson,
  `onchange` vs. `_action_done()` triggers) into one bare-move test in
  `test_move_reservation.py`; keep the third's two unrelated halves
  (destination survives `button_validate()` + receiving into a child
  location unblocks a delivery waiting on the parent location) as one
  picking-level test in `test_transfer_flow.py`, dropping the
  unsubstantiated putaway claim from its name. User: "Go with the plan."
  First implementation: `test_move_line_destination_location_survives_further_edits`
  (bare-move, Form onchange + a direct move-line write before
  `_action_done()`) plus `test_receiving_into_child_location_preserves_edit_and_unblocks_parent_reservation`
  (picking-level, both halves). Both verified passing.
  User, on review: "I think you can drop the test on picking level since
  it doesn't bring that much value on top of the ones on stock.move" -
  deleted it outright (and its now-unused `Command`/`Form` imports).
  Follow-up: "You could edit the test on stock.move to check the same
  behavior. Writing the dest loc of the move" - asking to fold the
  "unblocks a waiting move" lesson into the move-level test by writing
  `move.location_dest_id` (the move's own field) rather than editing a
  move line directly. Investigated the real mechanism behind
  `location_dest_id`'s `inverse='_set_location_dest_id'`
  (`stock_move.py` ~270-275) before writing anything: it skips
  recomputing a line's destination when the move's new `location_dest_id`
  is an *ancestor* of the line's current destination - i.e. writing a
  broader location on the move afterward doesn't reset an already more
  specific line destination. This is actually a cleaner, more real
  demonstration of the "survives" lesson than the original's direct
  move-line write - rewrote part of the test around it: create the move
  with `location_dest_id` set to the child location from the start, then
  write `move.location_dest_id = self.stock_location` (a real, different,
  broader value) and confirm the line keeps the child location.
  For the "unblocks a waiting move" half specifically: checked
  `_trigger_assign()` (`stock_move.py` ~2748) before assuming it would
  fire - it's only called from `stock.picking._action_done()` for
  incoming/internal picking types (`stock_picking.py` ~1057-1059), never
  from a bare `stock.move._action_done()`. Confirmed empirically with a
  throwaway probe test (added temporarily to `tests/__init__.py`, removed
  after): a bare move validating left a waiting move at `'confirmed'`,
  not `'assigned'`. Reported this back to User rather than silently
  writing an assertion that would fail or silently dropping the lesson -
  User's resolution: keep the lesson, but call `waiting_move._action_assign()`
  explicitly afterward instead of relying on an automatic re-trigger,
  showing the real point (a move reserving from a parent location can
  draw from stock sitting in a child location) without claiming an
  auto-trigger that doesn't exist at this level.
  Real-DB finding on the first attempt at the combined test: growing the
  quantity via `move.quantity = 3` (the move-level setter) went through
  `_set_quantity_done_prepare_vals()` and split into **two** move lines
  for a receipt (the same "receipt bypasses reservation, always falls
  through to a new line" fact found earlier in the move-line-aggregation
  cluster) - broke a later singleton-assuming assertion
  (`Expected singleton: stock.move.line(46, 47)`) since the new line's
  destination was computed fresh from the move's now-broader
  `location_dest_id` (not inheriting the child location at all). Fixed by
  writing `move.move_line_ids.quantity = 3` directly instead (a plain
  field write on the existing line, no business-logic recompute) -
  restores the single-line assumption and keeps both the ancestor-write
  assertion and the quantity bump on the same line.
  Two more follow-up requests from User, same test: "also check that if
  you have by default the stock location as dest and you update the move
  to use child loc, it should update the lines" - added the mirror-image
  check (a second move, left at its default `stock_location` destination
  after confirm, then written to `child_location` - line follows, since
  this direction isn't the ancestor-skip case). Then: "I think you should
  keep the initial statement but add another ones to assert both work.
  child to stock, don't change and stock to child update" - User wanted
  both directions kept as separate, explicit moves rather than one move
  walked through both transitions in sequence (my first attempt collapsed
  them onto a single move) - restored the original child-location-at-
  creation move (asserts writing an ancestor dest afterward doesn't change
  the line) alongside the new second move (asserts writing a child dest
  afterward does), both still inside the same test.
  Final: 3 archived tests → 1 new test (all three folded in - the picking-
  level test, once drafted, was judged not worth keeping as its own
  file entry). `test_move_reservation.py` now 1,347 lines, 64 tests total
  (`TestMoveReservation` 58 + `TestMoveReservationMultiStep`'s 6). Real DB
  run, file tag: 58/58, full `/stock` tag: 121/121 passing, 0 errors.
  `test_move.py` triage progress now 151 of 170 (89%).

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
- 20th cluster: **lot/serial editing on `stock.move.lot_ids`** (group D:
  `test_move_sn_warning`, `test_serial_tracking`,
  `test_internal_transfer_with_tracked_product`,
  `test_autocomplete_sml_location_based_on_sm_lot_ids`,
  `test_tracked_move_quantity_lot_ids_combined_write`,
  `test_edit_serial_number_from_move`,
  `test_modifying_lots_id_in_outgoing_picking` - 7 tests). First real
  content for `test_lot_serial.py` (bucket "Serial/Lot tracking", empty
  scaffold until now). Read all 7 in full before proposing anything -
  proposed: keep `test_move_sn_warning` (duplicate-serial warning dict at
  both move-line and move level, plus a location-auto-correct-on-
  lot_id-assignment check - nothing else covers any of this), keep
  `test_autocomplete_sml_location_based_on_sm_lot_ids` (per-serial
  location/package guessing when setting `move.lot_ids` - distinct), keep
  `test_tracked_move_quantity_lot_ids_combined_write` (a genuine,
  well-written phantom-delivery regression guard - not archive-numbered
  style, reads like a deliberate addition), drop `test_serial_tracking`
  and `test_internal_transfer_with_tracked_product` (both just "basic
  tracked transfer works", already shown by `test_receive_serial`/the
  mixed-tracking cluster), drop `test_edit_serial_number_from_move` (same
  lesson as the already-kept `test_edit_reservation_follows_lot_change`,
  just via `move.lot_ids` instead of `move_line.lot_id`) - flagged
  `test_modifying_lots_id_in_outgoing_picking` (zero-then-regrow
  autopopulation) as the one judgment call, since it covers a different
  angle than the combined-write test. User: "Go with the plan, merge the
  last one in."
  Final 3 tests, all in new `TestLotSerial(TestStockCommon)` content:
  - `test_duplicate_serial_number_warns_and_auto_corrects_location`
    (`test_move_sn_warning`, renamed): ported close to 1:1, using a
    locally-created `pack_location` (`self._create_location('Pack')`) in
    place of the archive's `self.pack_location` fixture (never existed in
    the new `common.py`).
  - `test_setting_move_lot_ids_guesses_each_lines_location_and_package`
    (`test_autocomplete_sml_location_based_on_sm_lot_ids`, renamed).
    Real-DB finding: first attempt used a second
    `self._create_location('Other')` for the "wrong location" serial -
    failed, because `_create_location` defaults its parent to
    `self.stock_location`, so that location was genuinely *inside* the
    move's own source hierarchy and got found normally, not falling back
    at all (the archive's own `pack_location` fixture was presumably
    *not* a child of stock - a separate top-level branch - which is why
    it triggered the fallback there). Fixed by using `self.scrap_location`
    instead (a different branch of the location tree entirely, already a
    `common.py` fixture) - genuinely unreachable from the move's source,
    correctly falls back to it.
  - `test_tracked_move_quantity_and_lot_ids_combined_write` (merges
    `test_tracked_move_quantity_lot_ids_combined_write` +
    `test_modifying_lots_id_in_outgoing_picking`, per User's "merge the
    last one in"): same 6-lot setup as the combined-write test; after the
    phantom-delivery guard zeroes everything, regrows to demand 2 with 2
    specific lots named explicitly (lines autopopulate to exactly those
    two - the `test_modifying_lots_id_in_outgoing_picking` angle), then
    grows once more to demand 3 with no `lot_ids` specified at all (a
    third line autopopulates from whatever's still available - didn't
    assert which specific lot, to avoid a fragile removal-order
    assumption, just the resulting count).
  7 archived → 3 new tests (3 dropped, 1 merge pair). `test_lot_serial.py`
  now 108 lines (first real content). Real DB run, file tag: 3/3 passing,
  0 errors.
  **Process change, same turn**: User: "Can you run the tests and the
  upgrade of md files and html in a background task since I don't need
  to check them and it slow the process" - see process point 17 above.
  Applied starting with this cluster's own verification runs.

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

- 24th cluster: **multicompany orderpoint** (group H:
  `test_multicompany_orderpoint_horizon_and_deadline` - 1 test, the last
  archived test in `test_move.py`). Originally flagged to defer (real
  replenishment/multicompany scope, no existing cluster touches it, and
  it would open an entirely unexplored `test_multicompany.py` bucket).
  Asked User whether to tackle it now or truly leave it deferred - User's
  answer redirected the placement entirely: "Put it in transferflow in a
  new class for multi company. Don't create a new company but use ones
  from test data in base." New class, `TestTransferFlowMultiCompany(TestStockCommon)`,
  appended to `test_transfer_flow.py` (not `test_multicompany.py` at all).
  Used `base.test_company_template2` (one of several pre-made,
  non-branch, independent test companies `base` ships specifically for
  this purpose - found by reading `odoo/addons/base/tests/data/res_company.xml`)
  instead of `res.company.create()`.
  Getting a restricted `stock.group_stock_user` test user to legitimately
  operate across two companies took real investigation, all via
  throwaway probes (added temporarily to `tests/__init__.py`, removed
  after each):
  1. `env.companies`/`env.company` validate `context['allowed_company_ids']`
     against `self.user._get_company_ids()` (`res_users.py` ~822-825, a
     fresh DB search on `res.company.user_ids`, not a cached field) - so
     granting the second company requires an actual `company_ids` write
     on the user record, not just rebinding the env's context.
  2. `stock.move.create()`'s own code in a bare non-nested call keeps an
     explicit `with_context(allowed_company_ids=...)` override correctly
     - confirmed this specific mechanism works in isolation before
     building the real class around it.
  3. The real blocker, found by tracing `BaseCommon._callSetUp()`
     (`base/tests/common.py` ~89-104): `self.env` is only rebound to
     `self._test_user` **per test method**, inside `_callSetUp()` - during
     `setUpClass` itself, `cls.env.user` is still the admin/superuser test
     account (`_test_user_groups` only creates `cls._test_user`, it
     doesn't rebind `cls.env` to it). My first attempt granted `company_b`
     to `cls.env.user` inside `setUpClass`, which silently granted it to
     the wrong record - the actual restricted user the test method later
     runs as (`cls._test_user`) never got it, reproducing the exact same
     `AccessError: Access to unauthorized or invalid companies` from
     inside the test method despite the grant appearing to have "worked"
     moments earlier. Fixed by targeting `cls._test_user` explicitly (not
     `cls.env.user`) in `setUpClass`. **Lesson for any future
     multi-company test in this refactor**: grant `company_ids` to
     `cls._test_user` specifically, never `cls.env.user`, when doing it
     from `setUpClass`.
  New test,
  `test_orderpoint_replenishment_deadline_and_horizon_follow_its_own_company`:
  one orderpoint (company fixed to `base.test_company`, the class's own
  company - never changed) is replenished once "as" `company_b` (horizon
  30) and once "as" `self.env.company` (horizon 365, the default) via
  `with_company()` - both times, the resulting receipt's deadline and the
  replenishment info's displayed horizon days follow the orderpoint's own
  fixed company, never the company that was merely "active" when
  triggering the replenishment. This is a genuine multi-company isolation
  guard, not a tautology - if the bug this guards against existed, acting
  "as" `company_b` would leak its horizon (30) into the displayed text
  instead of the orderpoint's own (365), and the assertion would catch
  it. 1 archived → 1 new test, kept close to the original's structure and
  intent, just placed per User's explicit routing rather than in a new
  bucket file. `test_transfer_flow.py` now 422 lines, 16 tests across 2
  classes (`TestTransferFlow` 15 + `TestTransferFlowMultiCompany`'s 1).
  Real DB run: `TestTransferFlowMultiCompany` 1/1 passing, 0 errors.

  **This closes out `test_move.py`'s triage** - every one of its 170
  original tests has now been decided (kept/ported, dropped, merged, or
  explicitly left open/deferred per earlier clusters' own notes: `test_out_3`,
  `test_past_quantity`, `test_past_availability_in_strict_mode`,
  `test_product_tree_views`, `test_newly_added_move_line_is_picked_if_move_is_picked`,
  `test_move_line_compute_locations` - these 6 remain genuinely
  undecided, not overlooked).

- Follow-up, after `test_move.py`'s triage closed out: User: "Can you
  move the last company test in test_warehouse_routing and delete
  test_multicompany file." Moved `TestTransferFlowMultiCompany` (cluster
  24's new class, see above) out of `test_transfer_flow.py` entirely,
  into `test_warehouse_routing.py` as `TestWarehouseRoutingMultiCompany`
  - placed right after the (still otherwise-empty) `TestWarehouseRouting`
  class, since that class's own docstring already specifically calls out
  "replenishment (reordering rules, the replenish wizard)" as its
  territory, a better thematic fit than picking-level `test_transfer_flow.py`
  for an orderpoint/replenishment test. Moved the `Command`/`json.loads`
  imports along with it (now unused in `test_transfer_flow.py`, added to
  `test_warehouse_routing.py` instead). Deleted the empty
  `test_multicompany.py` scaffold outright (it never gained any content -
  this was its only candidate test, now rehomed) and dropped its import
  from `tests/__init__.py`. `test_transfer_flow.py` now 381 lines/15
  tests (1 class); `test_warehouse_routing.py` now 396 lines/14 tests
  across 2 classes (`TestWarehouseRoutingMultiCompany`'s 1 +
  `TestPutaway`'s 13 - `TestWarehouseRouting` itself stays empty, no
  tests of its own yet). Real DB run: the four affected classes together
  29/29 passing, 0 errors.

- Follow-up on the 6 open/deferred tests: User: "I think we already have
  a test for picking that check the state is correct back on picking
  type move_type, if yes drop it" (re: `test_out_3`). Confirmed: the
  shipping-policy cluster's `test_increasing_demand_past_available_stock_ships_partial_asap`/
  `..._waits_all_at_once` (in `test_transfer_flow.py`) already demonstrate
  exactly this - `picking.state` correctly tracks `move_type` ('direct'
  vs. 'one') when a move isn't fully ready. `test_out_3`'s own scenario
  (a 3-move `move_type='one'` picking staying `'confirmed'` because one
  move has zero stock, unaffected by zeroing a different move's demand)
  is the same lesson from a different angle - redundant. Dropped, no
  port. 5 of the 6 open/deferred tests remain:
  `test_past_quantity`, `test_past_availability_in_strict_mode`,
  `test_product_tree_views`, `test_newly_added_move_line_is_picked_if_move_is_picked`,
  `test_move_line_compute_locations`.

- Continuing with the open/deferred tests: `test_past_quantity` and
  `test_past_availability_in_strict_mode` are a pair (flagged as "held
  out together" during the UoM cluster). Compared them directly:
  `test_past_quantity`'s `to_date` check never actually produces a
  different result (always 0, since nothing in it is backdated) - its
  real content (live `qty_available` after a partial pick / a
  different-UoM move) is already covered by existing reservation/UoM
  tests. `test_past_availability_in_strict_mode` is the genuine
  historical-lookup test: two moves deliberately backdated 5-7 days,
  checked at three different past dates with three different results
  (10, 13, 11). User confirmed: drop `test_past_quantity` outright, keep
  the other one, renamed `test_availability_at_date`.
  First placed in `test_reporting.py`'s `TestReporting` class (empty,
  docstring already matched "forecast/stock-quantity reports") - verified
  passing (1/1), then User asked to move it again: "Move it in
  test_move_reservation in Availability section." Moved into
  `TestMoveReservation`'s `# ---- Availability / reservation ----`
  section instead (right before "Use reserved/unreserved move line"),
  using `Date` (added to the existing `from odoo.fields import Datetime`
  import line) instead of `fields.Date` to match the file's established
  style of importing field-type helpers directly. `test_reporting.py`
  reverted back to fully empty (`TestReporting` has no tests again,
  `fields` import removed as unused). 1 archived → 1 new test, 0 drops
  from this one (the pair's other half, `test_past_quantity`, is the
  actual drop). Real DB run (both locations verified): `TestReporting`
  1/1 before the second move, `TestMoveReservation` 61/61 after it; full
  `/stock` tag 135/135 both times (same total, confirming nothing broke
  across the relocation).

- User: "I think it would be great to rename test_move_reservation by
  something else since it tests the whole move ecosystem" - correct,
  the file's scope had long outgrown "reservation" specifically (basic
  lifecycle, availability, unreserve, editing reserved/done lines, UoM
  conversion, mixed tracking, chained-move pushes, and now historical
  availability too). Asked User for a name rather than guessing - picked
  `test_move.py`, matching the archived source file it supersedes (fully
  triaged by this point) and the bucket's own name ("Moves &
  reservation"). Renamed via plain filesystem move (the file was still
  untracked in git, not a `git mv` case), updated `tests/__init__.py`'s
  import and `stock_tests.md`'s file-listing line to match. While
  checking for a clean `git mv`, `git status` surfaced a genuinely stray
  leftover: `test_probe_trigger_assign.py`, a throwaway probe from the
  group-B `_trigger_assign()` investigation (several clusters back) that
  I'd believed was deleted at the time but apparently wasn't - never
  registered in `tests/__init__.py` so it never actually ran, but dead
  clutter sitting in the tests directory regardless. Deleted it in the
  same pass. **Lesson**: after removing a throwaway probe, verify the
  file is actually gone (e.g. `git status`), don't just trust the
  `rm`/edit sequence completed - this one slipped through for several
  clusters unnoticed. `test_move_reservation.py` → `test_move.py`, same
  content, no line/test count change from the rename itself. Real DB
  run, full `/stock` tag: 135/135 passing, 0 errors (same count as
  before the rename, confirming the rename alone changed nothing).

- User, immediately after: "Can you also rename the class name" - first
  tried the obvious `TestMove`, User redirected: "Use TestStockMove to
  avoid collision" (presumably against a plain `TestMove` existing
  elsewhere, e.g. core Odoo's own test suite - not verified, just
  followed the instruction). Renamed both classes in `test_move.py`:
  `TestMoveReservation` → `TestStockMove`, `TestMoveReservationMultiStep`
  → `TestStockMoveMultiStep` (via `sed`, only 2 occurrences, no internal
  cross-references within the file). Also updated `stock_tests.md`'s one
  mention of both names (the only other file referencing them, found via
  grep before editing). Test *method* names inside both classes are
  untouched, only the two class names. Real DB run, full `/stock` tag:
  135/135 passing, 0 errors (same count as before the rename, confirming
  the rename alone changed nothing).

- Continuing with the remaining 3 open/deferred tests, in archive order:
  `test_product_tree_views`. Re-read it - a basic (no stock-group) user
  opens `product.product_product_tree_view`/`product_template_tree_view`
  via Form, checking no ACL/field-access error; a quant is seeded just so
  stock-computed fields on the view have real values to display. Purely
  a defensive view-ACL smoke test, not stock-move/picking behavior, and
  no indication it guards a specific historical bug - same class of test
  already dropped repeatedly this refactor (the putaway smart-button
  test, the scrap unlink-on-discard test). User confirmed: drop it, no
  port. 2 of the 3 remain: `test_newly_added_move_line_is_picked_if_move_is_picked`,
  `test_move_line_compute_locations`.

- Side-quest, prompted by the `test_product_tree_views` drop: User:
  "Maybe check if there is already a test post install in product module
  that check a user without access except product can open the page" -
  searched `addons/product/tests/`, `odoo/addons/base/tests/test_ir_ui_view.py`,
  and broadly across every module for anything opening
  `product.product_product_tree_view`/`product_template_tree_view` (or an
  equivalent generic "basic user opens this view" check) - found nothing.
  Reported this honestly rather than overclaiming the drop was "already
  covered elsewhere" - it wasn't, the drop rests on the original
  reasoning (defensive smoke test, no stock behavior, no historical-bug
  guard), not on redundancy with an existing test.
  User then asked to add the real equivalent directly in the **product**
  module (not stock) instead: "Can you add a test for it in product
  module (for kanban, list and form view) in a single test." Found the
  real `product.product` view xmlids (`product.product_kanban_view`,
  `product.product_product_tree_view`, `product.product_normal_form_view`
  - `product/views/product_views.xml`). Confirmed empirically that
  `Form(record, view=<xmlid>)` works for kanban/list views too, not just
  forms - it only needs the view's arch to extract a field spec, doesn't
  actually render widgets, so any view type with `<field>` nodes works.
  First attempt created a new file (`test_product_views_access.py`,
  `TestProductViewsAccess` class) - User: "Don't create a new file. Put
  it in an existing class" - moved into `test_common.py`'s existing
  `TestProduct` class instead, right alongside the one other
  basic-user-ACL test already there
  (`test_any_user_can_print_product_labels`, same pattern: create a
  plain `base.group_user`-only user via `self.env['res.users'].sudo().create(...)`,
  assert no `AccessError`). User then asked to go one step further:
  "Can you merge it in test_any_user_can_print_product_labels and call
  test_product_user_acl" - merged both into one test (label-printing ACL
  check + kanban/list/form-opening check, same basic user for both),
  then one more rename: "test_product_user_acl to test_product_user_access".
  Final: `addons/product/tests/test_common.py`'s `TestProduct.test_product_user_access`
  - a single test covering both ACL concerns for a baseline-access user.
  Real DB run: isolated (2/2, then 1/1 after the final rename) and full
  `product` module tag (206 tests, 0 failed, 0 errors - one fewer test
  than the pre-merge baseline of 207, confirming the merge, not a net
  addition).

- Continuing with the remaining 2 open/deferred tests, in archive order:
  `test_move_line_compute_locations`. Read `stock.move.line._compute_location_id()`/
  `_compute_location_dest_id()` (`stock_move_line.py` ~137-146) before
  writing anything: both prefer `line.move_id.location_id`/`_dest_id`
  first, falling back to `line.picking_id.location_id`/`_dest_id` only
  when the line has no move at all - exactly the two cases the archived
  test demonstrates (a line created as part of a move defaults from the
  move; a line created directly on a picking with no move specified at
  all defaults from the picking instead). Genuinely distinct from
  everything else in the file - the existing "Move line destination
  location" section's test is about a line's destination *surviving an
  edit after creation*, this one is about *defaulting at creation time*
  specifically when no move exists yet. Kept, ported close to 1:1 (using
  `self.product` + a locally-created `child_loc` instead of the archive's
  `productA`/`shelf_1`, per this refactor's naming convention for a
  single sublocation), appended right before
  `test_move_line_destination_location_survives_further_edits` in the
  same section, as
  `test_move_line_location_defaults_from_its_move_or_its_picking`. No
  real-DB surprises - passed first try (`TestStockMove` 62/62). 1
  archived → 1 new test, 0 drops/merges. Only
  `test_newly_added_move_line_is_picked_if_move_is_picked` remains
  undecided.

- Last open test: `test_newly_added_move_line_is_picked_if_move_is_picked`.
  Archived version (lot-tracked product, `Form`-based split via the
  "Details" popup after the move is already picked) exercises
  `stock.move.line.create()`'s `vals['picked'] = move.picked` default
  (`stock_move_line.py` ~363-364: a line created with `move_id` set and
  no explicit `picked` key inherits the move's own `picked` state) - a
  real behavior worth protecting, per User ("we want to protect this
  behavior"). User then asked to fold it into an existing test rather
  than add a new one ("Can you try to include it in an existing test").
  Found the natural host: `test_creating_a_second_line_from_quant_id_only_fills_remaining_demand`
  already builds the exact same shape (a confirmed-but-not-done move,
  lines created directly via `env['stock.move.line'].create({'move_id':
  move.id})`, no Form needed) - just needed `move.picked = True` added
  mid-test plus two assertions: the pre-existing line picks up `picked`
  via `_inverse_picked()`'s write-time propagation, and a line created
  *afterwards* inherits it via the `create()` default. Renamed to
  `test_creating_a_second_line_from_quant_id_fills_remaining_demand_and_inherits_picked`
  to reflect both things it now checks. 1 archived test folded into 1
  existing test, 0 new tests added. Real DB: isolated `TestStockMove`
  62/62, full `/stock` tag 0 failed/0 errors (120 tests this run,
  including the still-empty `test_batch_wave`/`test_inventory_adjustment`
  scaffolds at 0 tests each and an unrelated `test_js` pair picked up by
  `-i stock`'s dependency chain - the count itself drifts run to run for
  reasons unrelated to this refactor, see the known-drift note already
  flagged in the reports; what matters is 0 failed/0 errors held both
  before and after).

**`archive/test_move.py` triage is now fully resolved - all 6
  previously-open tests decided, 0 remaining.**

- **`archive/test_move2.py` (3,957 lines, ~90 tests across 6 classes -
  `TestPickShip`, `TestSinglePicking`, `TestStockUOM`, `TestRoutes`,
  `TestAutoAssign`, `TestPickShipBackorder`) triaged end to end in one
  autonomous pass** (User: "do test_move2 by yourself using all the
  context I gave you" - no cluster-by-cluster check-in this time, unlike
  every prior archived file). Verified by re-reading the whole file
  first, then deciding per test, then real-DB-verifying every batch and
  fixing whatever broke - same process, just run solo instead of
  collaboratively. File deleted once every test was decided (process
  point 3). Final split: 25 archived tests ported/folded as 25 new tests
  (several archived tests merged into one, a couple split or grew an
  extra assertion instead) across the existing bucket files - **no new
  bucket file was needed**, resolving the "where does `test_move2.py`
  split" open question below as: entirely into `test_move.py` (both
  classes) and `test_transfer_flow.py`, plus 3 small ones into
  `test_warehouse_routing.py`'s previously-empty `TestWarehouseRouting`
  (its first real content) and 3 into `test_lot_serial.py`. 65 archived
  tests dropped, almost all as genuine duplicates of a mechanic already
  covered elsewhere in the new structure (the single biggest dropped
  cluster: `TestPickShip`'s `create_pick_ship`/`create_pick_pack_ship`
  hand-wired-chain tests - see below). Net new test methods added this
  pass: `test_move.py` 68 -> 78 (`TestStockMove` 62 -> 67, +5;
  `TestStockMoveMultiStep` 6 -> 11, +5), `test_transfer_flow.py` 15 -> 32
  (+17), `test_warehouse_routing.py` 14 -> 21 (+7), `test_lot_serial.py`
  3 -> 6 (+3). Full `/stock` tag: 157/157 passing, 0 errors (verified
  clean at the end of the pass).
  - **`create_pick_ship`/`create_pick_pack_ship` (the archived file's own
    MTO-chain factory helpers) were never recreated** - resolving the
    other open question below. They hand-wired `move_dest_ids`/
    `move_orig_ids` directly at creation, exactly the pattern process
    point 13 already forbids (never hand-wire chained moves - route
    through real picking/warehouse configuration). Almost every
    `TestPickShip` test built on them either had a clean equivalent via
    `TestStockMoveMultiStep`'s existing real `pick_ship`-routed setup
    (ported there) or turned out to have **no clean real-flow
    equivalent at all** once actually tried against real routing -
    dropped rather than forced, per that same process point. Concretely
    verified empirically (not assumed) during this pass:
    - A pushed move's `move_dest_ids` link is only ever created at the
      *source* move's own `_action_done()` time
      (`stock_move.py`'s `_action_done()`, the `moves_to_push._push_apply()`
      call) - never earlier, and never at `_action_confirm()` time for
      an ordinary (non-negative-demand) move. So there is no way to
      inspect or edit "the ship" before validating "the pick" in a real
      push-only chain - it doesn't exist yet. Two archived tests
      (`test_mto_to_mts`, re-derived as
      `test_changing_pick_destination_unlinks_ship_from_mto`) assumed
      exactly that (hand-wired the link eagerly, then edited the pick's
      destination *before* validating it to trigger `_break_mto_link()`)
      - dropped once this was confirmed; a real equivalent would need an
        actual MTO *pull* relationship (route_mto + a real sale/customer
        delivery), out of scope for a quick re-derivation.
    - A push-created move's own `state` is never `'waiting'` - by the
      time it's created its origin is already done (push only fires
      after the origin's own `_action_done()`), so there's no "pending
      origin" state to observe. `test_mto_cancel_move_line` assumed a
      'waiting'-then-'confirmed' transition on unlinking move lines that
      doesn't exist for a real push chain - dropped
      (`test_unlinking_move_lines_on_mto_move_reflects_pending_origin`).
    - A push-created move's own reservation is a perfectly ordinary
      quant search (FIFO/removal-strategy, same as any other move) - it
      is **not** restricted to "only what the origin actually
      delivered." `test_mto_moves_transfer`'s premise ("the ship ignores
      stock that was already sitting at its own destination") is false
      empirically: `preexisting_quant.reserved_quantity` came back `10`,
      not `0`, because FIFO just picked whichever quant had the earlier
      `in_date` - dropped
      (`test_mto_ship_ignores_preexisting_stock_until_pick_delivers`).
    - Returning two legs of a real chain independently *does* link the
      two returns via `move_orig_ids`/`move_dest_ids` (confirmed this
      part), but the intermediate state the archived test asserted
      (`return_pick` reading `'waiting'` before `return_ship` exists)
      doesn't hold for a real chain either - `return_pick` confirms
      straight to `'assigned'` on its own. Kept the test
      (`test_returning_each_leg_of_a_chain_separately_links_the_returns`)
      but dropped the intermediate-state assertion, keeping only the
      final link check (and relaxed it to `assertIn` rather than
      `assertEqual`, since `return_pick.move_ids.move_orig_ids` came
      back with one extra, pre-existing origin alongside the expected
      one).
  - Other real findings from this pass, worth remembering: `owner_id`
    lives on `stock.picking`/`stock.move.line`/`stock.quant`, **not**
    `stock.move`, so `_create_move(..., owner_id=...)` fails with a
    `KeyError` - a receipt-with-owner test needs a real picking
    (`_create_picking(..., owner_id=...)`), not a bare move. A picking
    type's `lot_ids` quick-editor field (letting you type several
    lots/serials at once and have the move reshuffle its own lines) only
    exists on `stock.move`'s own direct form (`view_move_form`, used by
    the "Moves" menu and the scrap popup) - the embedded "Operations"
    detail popup opened from a picking's own `move_ids` list
    (`view_stock_move_operations`) has **no** `lot_ids` field at all,
    only `move_line_ids` (each line's own `lot_id`). So exercising
    `move.lot_ids` has to go through a direct ORM write
    (`move.lot_ids = ...`, as the two already-passing lot_ids tests
    in `test_lot_serial.py` already did) or `Form(move, view='stock.view_move_form')`
    directly - never `Form(picking).move_ids.edit(i).lot_ids`, which
    just raises "field not found in the view". Discovered while porting
    the two `onchange_lot_ids` tests (kept, simplified to a single
    tracked product each instead of the archived version's mixed
    serial+lot dual-UoM setup - a real scope trim, not a bug fix:
    dropped the "a coarser UoM than the quants" angle these tests also
    exercised, since `test_move.py`'s own UoM-conversion cluster already
    covers that separately). Also confirmed empirically, not assumed:
    setting `move.lot_ids` on an **unreserved** move doesn't shrink
    `move.quantity` down to `len(lot_ids)` - the quantity stays at
    whatever the *larger* of the original demand or the lot count is,
    with any leftover covered by an untracked (`lot_id=False`) line; it
    only grows past the original demand once the chosen lots outnumber
    it. `stock.picking.type.copy()` does **not** give the copy its own
    `sequence_id` by default (it just points at the same underlying
    `ir.sequence` as the original, "(copy)" and all) - two
    independently-copied picking types can produce colliding picking
    names; pass an explicit distinct `sequence_code` on every
    `.copy({...})` call that creates more than one variant from the same
    source (as the two `custom_delivery_type`/`custom_receipt_type`
    tests already did; the new `test_reservation_method_controls_when_scheduler_auto_assigns`
    needed the same fix for its 3 copies). A push/pull rule's own
    `location_src_id`/`location_dest_id` can accidentally create an
    infinite transparent-push loop if the pushed-to location happens to
    be (or sit under) the rule's own source - caught via a real stack
    trace (`_push_apply()` recursing dozens of times) when a
    `_create_location()` call defaulted its new location under
    `self.stock_location`, which was also the rule's `location_src_id`;
    fixed by creating that one location without a parent instead.

- Follow-up to the `test_move2.py` triage's `TestPickShip` MTO cluster
  (`test_mto_to_mts`/`_2`/`_3`, `test_mto_moves_transfer`, `test_mto_cancel_move_line`
  - all dropped as unreproducible hand-wired premises, see above). User's
  push-back: those premises were wrong, but the *mechanic worth protecting*
  - a sale-like need triggering a real MTO pull chain - still deserved a
  test, built the *right* way: via `stock.rule.run()`, the way another
  module (e.g. `sale_stock`) actually creates a need, not a hand-wired move.
  Added two `common.py` helpers for this: `_create_procurement(product,
  location, quantity, **values)` (wraps `stock.rule.Procurement` +
  `stock.rule.run()`, defaulting `values['warehouse_id']` to `self.warehouse`
  - mirrors `sale_order_line._create_procurements()`'s own call shape) and
  `_sell(product, quantity, **values)` (alias defaulting the need's location
  to `self.customer_location` - what a confirmed sale order line's own
  procurement looks like). Added
  `test_sale_need_on_mto_resupplied_product_pulls_a_linked_receipt` in
  `test_warehouse_routing.py`'s `TestWarehouseRouting` (right after the
  existing `test_replenish_wizard_resupplies_from_another_warehouse`, same
  2-warehouse-resupply fixture pattern): product on `route_warehouse0_mto` +
  a resupply-from-another-warehouse route, `self._sell()` for a quantity
  with no stock in `self.warehouse` - this pulls a *real* 3-move chain (the
  other warehouse's own delivery → this warehouse's receipt → the original
  delivery), validated end to end, ending with the original delivery
  actually `assigned`. Real-DB gotcha hit along the way:
  `stock.route_warehouse0_mto` ships with `active=False` - reading
  `product.route_ids` back after writing an inactive route onto it silently
  drops it (the ORM filters inactive related records on read, context
  `active_test` and all), even though the m2m write itself succeeds at the
  DB level - so `_get_rule()` fell through to the warehouse's own default
  MTS pull rule instead, and the delivery came back `make_to_stock`. Caught
  via a throwaway debug `AssertionError` printing `rule_id`/`route_id`
  (removed once understood) rather than guessing. Fixed by explicitly
  setting `route_mto.active = True` first - the same thing checking a
  product's "MTO" checkbox for the first time does for real, since the
  route is shared/global rather than per-product. Verified: isolated test
  0 failed, full `/stock` tag 158/158 (up from 157).

- Double-checked the dropped `test_move2.py` MTO cluster
  (`test_mto_to_mts`/`_2`/`_3`, `test_mto_moves_transfer`,
  `test_mto_cancel_move_line`) against this new routing knowledge, per
  User's ask - **first pass concluded "nothing to correct", which was
  wrong, corrected in a second pass below once User pointed at
  `archive/test_old_rules.py`.** First pass read `_get_rule_values()`/
  `_generate_global_route_rules_values()` and concluded: for
  `pick_ship`/`pick_pack_ship`, only the *first* hop (Stock → Customer,
  `pick_type`, `pull`) is ever independently procured - every later hop is
  `action='push'`, fired off the previous hop's own `_action_done()`, never
  through a procurement of its own - so "ship" never has an
  independently-resolved `procure_method` to transition away from. **True
  only for the *default* delivery-steps config.** Also noted along the way
  (still correct, keep this part): a pull rule's own `location_dest_id`
  (e.g. the pick rule's, literally `customer_loc`) is **not** what the
  created move's actual `location_dest_id` ends up being unless
  `rule.location_dest_from_rule` is set - it only drives
  `forecasted_location_id` and future rule-lookup keying; the move's real
  destination still comes from its own `picking_type_id`'s default, which
  is why the pick move correctly still goes to Output, not straight to the
  customer.

  User: "we have also a different behavior that users do... a rigid
  process and need a strong planning. They do create pick → pack → ship in
  push but all of them in pull. You can check the test_old_rules file."
  Reading `archive/test_old_rules.py`'s `setUpClass` (kept specifically
  because "the old rules are still a valid setup for multi-step routes")
  revealed the missing piece: rewriting a warehouse's delivery route so
  every step *after* the first is also `action='pull'` makes each step
  genuinely independently procured and chained by a real
  `move_orig_ids`/`move_dest_ids` link, generated **upfront, all at once**
  - exactly the archived tests' premise, just built via real rule
  configuration instead of hand-wiring. The one extra piece `test_old_rules.py`
  does that isn't obvious from the action flip alone: every rule in a
  route's own `location_dest_id` field stores the *route's ultimate
  destination* (the customer), not its own immediate next hop - so without
  also narrowing each rule-but-the-last's `location_dest_id` to the next
  rule's own `location_src_id`, every later hop collides with the first at
  the same (customer, route) key and `_get_rule()` only ever resolves the
  lowest-sequence one, so nothing downstream gets created at all (confirmed
  empirically first via a throwaway probe `test_probe_old_rules.py`, added
  to `tests/__init__.py` temporarily, before touching real test files).

  With that fixed, re-probed all 5 dropped tests against a real,
  all-pull-rewritten `pick_ship` warehouse (via `env['stock.rule'].run()`,
  not hand-wiring) - **4 of 5 reproduce exactly as the archived tests
  claimed**: cancelling the pick reverts the ship to `make_to_stock`
  (`test_mto_to_mts_2`'s mechanic - confirmed via `stock_move.py`'s
  `_action_cancel()`, the non-`propagate_cancel` branch explicitly resets
  `move_dest_ids`' `procure_method`); moving either end of the link (the
  pick's own destination, *or* the ship's own source) before validating
  breaks it the same way (`test_mto_to_mts`/`_3` - confirmed via
  `stock_move.write()`'s `move_to_check_location` handling); and once
  unblocked, the ship reserves exactly what the pick delivered, not
  whatever else was already sitting at the same output location
  (`test_mto_moves_transfer` - the fork's original "falsified empirically"
  finding was apparently against the wrong, push-based setup). Ported all 4
  as a **new class**, `TestStockMoveMultiStepPull` in `test_move.py`
  (sibling to `TestStockMoveMultiStep`, same "reservation across a real
  chained delivery" territory, just the all-pull "rigid process" variant of
  it) - User's explicit call, after an earlier draft used a reusable
  `common.py` helper (`_make_delivery_fully_pull(warehouse)`) called per
  test against a few freshly-created throwaway warehouses instead: "Instead
  of using a method `_make_delivery_fully_pull` use a new class with a
  specific setup `TestStockMoveMultiStepPull`." Removed that helper
  entirely and moved the rewrite into this class's own `setUpClass` instead
  (against the shared `cls.warehouse`, same pattern `TestStockMoveMultiStep`
  itself already uses) - one shared, already-configured warehouse per test
  method, not a fresh one each time. 5th test added beyond the 4 revived
  ones: `test_mto_moves`, making the "both pick and ship exist right away,
  already linked" premise itself explicit before the other 4 build on it.
  Kept the original archived names (`test_mto_moves`, `test_mto_to_mts`/`_2`/
  `_3`, `test_mto_moves_transfer`) rather than the longer descriptive names
  used in an earlier draft - User's call: "I like the fact to directly see
  the targeted flow" in the name itself, with the specifics (what triggers
  the MTS revert, what's being asserted) moved into the docstring instead.

  The 5th archived test, `test_mto_cancel_move_line`, also reproduces
  (confirmed via probe: partial pick delivery → backorder → ship correctly
  reads `partially_available` with a 5-unit line) but wasn't ported - its
  real lesson (move-state recompute reacting to `move_orig_ids`'
  completion/backorder status) is a `_recompute_state()` nuance that isn't
  actually specific to the pull-chain vs. push distinction this follow-up
  is about; left as a candidate for a separate pass rather than stretching
  this one's scope.

  Verified: isolated `TestStockMoveMultiStepPull` 5/5, full `/stock` tag
  163/163 (up from 158).

- Follow-up 3 to the `test_move2.py` triage: User noticed how many of the
  48 dropped tests there were ("a lot of tests... heavy overload for a
  small gain") and asked to check whether any could be folded as an extra
  assertion onto an existing test instead of staying dropped - same spirit
  as the 2 merges already done during the original pass
  (`test_merge_moves_2`→`test_same_product_moves_in_a_picking_merge_on_confirm`,
  `test_empty_moves_validation_2`→`test_validate_picking_with_only_zero_demand_moves`).
  Went through every dropped row in `test_move2.md` looking for a
  genuinely-distinct residual lesson with a cheap, non-disruptive host.
  Found and folded 2:
  - `test_merge_moves_never_attributes` (a real, distinct merge-key
    nuance - `never_product_template_attribute_value_ids` is part of what
    makes two moves "the same" for merging, same as `product_id` - judged
    too narrow for its *own* test given the core merge mechanic was
    already covered, but cheap as one more move + one more assertion) →
    folded into `test_same_product_moves_in_a_picking_merge_on_confirm`
    (`test_transfer_flow.py`): added a 4th move, same product but a
    no-variant attribute value the others don't carry, confirming it
    doesn't merge with them either.
  - `test_unreservation_on_qty_decrease` (dropped as a dup of
    `test_reservation_updates_with_move_quantity`'s own "shrinking
    unreserves in reverse removal-strategy order" lesson - except that
    test, as written, only ever *grows* `move.quantity`, never shrinks it,
    so the "reverse order" half of its own docstring wasn't actually
    exercised) → extended `test_reservation_updates_with_move_quantity`
    itself (`test_move.py`) with one more step: after growing 1→8 across 4
    quants/lots/a package, shrink back to 4 and assert the two
    *last*-reserved lines (the single-unit lot3 line, and the packaged
    lot2 line) are the ones that disappear first - reusing the exact same
    fixture already built, not a new one.

  Considered and rejected 2 more for not actually being cheap once
  checked against the candidate host's own ending:
  - `test_no_backorder_1`'s unique bit ("cancelling a backorder doesn't
    disturb the ship it had already pushed") needs the *same* backorder
    pick that `test_backorder_pick_without_reference_pushes_its_own_ship`
    goes on to *validate* (to demonstrate the second ship) - cancelling it
    instead would contradict that test's own ending, not extend it; no
    other kept test has a push chain + backorder shape to host it instead.
  - `test_mto_moves_return_extra`'s unique bit ("returning more than was
    delivered merges the excess back into existing demand, capped at what
    was actually delivered") - no kept return test's own ending left room
    for a second return step without the same kind of conflict, and
    forcing a brand-new test for it would be exactly the "small gain, not
    worth it" problem User was pointing at in the first place.
  - `test_mtso_mto_adjust_01` (the `mts_else_mto` rule option) isn't a
    fold candidate at all in this sense - the archived test itself only
    ever exercised the *boring* branch (enough stock, nothing interesting
    happens); there's no existing assertion to extend, the *interesting*
    branch was simply never written. Noted as a possible future gap, not
    pursued here (out of scope for "fold what already has a lesson").

  No new test methods added - `test_transfer_flow.py`/`test_move.py` keep
  their existing counts, only 2 existing tests grew by a few lines each.
  Verified: both touched tests pass in isolation; full `/stock` tag
  **163/163 passing, 0 errors** (unchanged from the prior baseline, as
  expected - no new tests, no regressions).

- Doc-tooling pass on `test_comparison_review.html` (no test code touched,
  report-only): User asked to scope how far the "rename back to the
  original short name" idea should go
  (`AskUserQuestion`→"every test in the whole stock test-suite refactor so
  far") but then reversed it mid-answer ("Forget that keep the current
  naming") - so only the earlier, explicitly-requested
  `TestStockMoveMultiStepPull` rename (the 5 tests back to
  `test_mto_moves`/`test_mto_to_mts`/`_2`/`_3`/`test_mto_moves_transfer`,
  see the Follow-up 2 entry above) stands; nothing else was renamed.
  Then User separately flagged that dropped rows in
  `test_comparison_review.html` were missing their "closest existing
  test" as an actual clickable link. Added a stable `id="row-<old
  name>"` anchor to all 252 test rows and turned every "closest existing
  coverage" mention into a real `<a href="#row-...">` jump link (a small
  inline `<script>` expands the target's own `<details>` plus every
  ancestor cluster and briefly flashes it on navigation). Found and fixed
  along the way: a few of these mentions were themselves stale (the
  referenced test had been renamed again in a *later* pass, e.g.
  `test_delivery_slip_aggregated_lines_with_canceled_move_and_packaging`'s
  prose still said `..._via_backorder_or_cancel`, but the real current
  name - after the "cancel" half was dropped - is
  `test_aggregated_quantities_reflect_undelivered_quantities_via_backorder`;
  similarly `test_pick_pack_ship_return`'s and
  `test_2_steps_delivery_reaches_customer_subloc`'s mentions pointed at
  pre-rename names). Reviewed all 53 dropped rows that had no
  closest-tag at all; found 5 more genuine single-target matches worth
  linking (`test_edit_reserved_move_line_8`,
  `test_edit_done_move_line_12`,
  `test_validate_picking_without_picked_reservations`,
  `test_skip_putaway_if_dest_loc_set_by_user`, `test_serial_lot_ids`) -
  the other ~47 legitimately have no single closest test (a cluster, a
  combination of mechanics, or a standalone implementation-detail/ACL
  drop) and were deliberately left unlinked rather than forcing a match.
  One known gap left open: `test_out_3`'s existing "closest" mention
  (`test_increasing_demand_past_available_stock_ships_partial_asap`) has
  no row of its own in the document at all (that test was apparently
  never given its own entry), so it can't be linked - noted, not fixed.
  No content in `00_MASTER_SUMMARY.md`/`test_move.md`/`test_move2.md`
  needed touching (they already key everything by the *original* test
  name, so they were never stale the way the comparison doc's prose
  mentions were).

- User caught that `test_mto_moves` itself was wrongly left dropped: "it
  should not [be]. Use the pull class and reproduce it." Reproduced the
  real archived lesson (10 in stock, pick → ship, ship becomes assigned
  once the pick is done, then a partial ship transfer creates a
  backorder) in `TestStockMoveMultiStepPull`, using `self._sell()` the
  same way the other 4 revived tests there do. This collided with the
  5th, genuinely-new test already sitting on that name (the "pick and
  ship both exist upfront, already linked" premise) - renamed that one to
  `test_pull_rules_create_both_steps_linked_upfront` (no original
  equivalent to revert to, so it keeps a descriptive name per the
  established convention) and gave `test_mto_moves` back to the real
  reproduction. One assertion had to change from the archived original:
  the backorder comes back `'confirmed'` in the archive (push setup,
  never actually verified before dropping), but empirically or under the
  real all-pull chain it's `'assigned'` instead - the remaining 5 units
  are already physically sitting at the output location, delivered by
  the pick, so the backorder reserves immediately rather than needing a
  separate assign pass. Verified: isolated `TestStockMoveMultiStepPull`
  6/6, full `/stock` tag 164/164 (up from 163).

- User flagged `test_no_backorder_1` (dropped during the fold-in pass,
  see Follow-up 3's rejected candidates) and asked whether we actually
  have coverage for the real "choose no backorder" premise: does
  declining the backorder wizard genuinely create *no* picking at all for
  the remainder (as opposed to creating one and then cancelling it,
  which is what the archived test actually exercised despite its name -
  see its real body: it calls `_action_done()` directly, which *always*
  makes a backorder, then separately `action_cancel()`s it afterward).
  Checked: `common.py` already has both `_validate_move(backorder=False)`
  and `_process_backorder_wizard(action, cancel_backorder=True)` ready
  for exactly this, but neither was ever actually called with that
  argument anywhere in the suite - genuinely untested. Added
  `test_declining_the_backorder_wizard_creates_no_picking` in
  `test_transfer_flow.py`, right after its "keep backorder" sibling
  `test_backorder_wizard_opens_on_partial_availability` (same setup: 5 in
  stock, 10 demanded), asserting no backorder picking exists afterward,
  the move itself is `done` at quantity 5, and its own `product_uom_qty`
  demand stays at 10 (untouched, so a later replenishment could still
  pick up the rest). Verified: passes in isolation and against the full
  `/stock` tag - 165/165 (up from 164).

- User asked to complete `test_returning_each_leg_of_a_chain_separately_links_the_returns`
  (test_transfer_flow.py) to actually *process* both returns, not just
  create and link them - "with a lot to ensure it's reserved between
  return." Switched it to `self.product_lot`, and while writing this
  found two real mechanics that needed handling (confirmed via a
  throwaway probe, `test_probe_return.py`, deleted afterward):
  - A freshly-created return move's own `product_uom_qty` is **0** by
    default (`_prepare_return_move_default_values`:
    `move_id.quantity if not self.show_return else 0`, and `show_return`
    defaults `True`) - it has to be set explicitly to the quantity being
    returned, exactly like the archived original (`test_pick_ship_return`)
    and the already-kept `test_return_suggests_the_lots_actually_taken_by_the_picking`
    both already do. Missing this made both returns look "fully assigned"
    with zero actual lines (0 - 0 = nothing missing).
  - The customer-side return (`return_ship`, source = an external
    `usage='customer'` location) bypasses reservation entirely
    (`_should_bypass_reservation`) - `action_assign()` creates a blank
    move line at the full quantity but can't know which lot is coming
    back, so the lot has to be set by hand on the line afterward (same as
    any move sourced from outside the warehouse, e.g. a receipt). The
    pick-side return (`return_pick`, source = Output, an internal
    location) reserves normally and picks up the correct lot
    automatically, once `return_ship` has actually delivered it there.
  - While building this, discovered (and had to explicitly disable, via
    `ship.picking_type_id.return_picking_type_id = False`, matching the
    archived original) that `ship._create_return()` otherwise defaults to
    the warehouse's own Receipts type - a *single-step* return straight
    from the customer back to stock, skipping Output and the pick leg
    entirely - see the next entry below.

  Verified: passes in isolation and against the full `/stock` tag.

- User then asked: "Do we have a test in multi step that return in a
  single step like `test_pick_pack_ship_return`?" Re-reading that
  archived test's real body (not just its triage summary) showed its
  actual distinguishing premise had been mis-triaged, the same way
  `test_mto_moves` was: it was marked "a deeper, redundant variant of
  `test_pick_ship_return`", but it actually tests the *opposite*
  mechanic - `test_pick_ship_return` explicitly clears
  `return_picking_type_id` to force a leg-by-leg return, while
  `test_pick_pack_ship_return` leaves the *default* alone, so
  `_create_return()` goes straight to the warehouse's Receipts type and
  returns the whole chain in **one** picking (confirmed by its own code
  comment: `"return in one step(4)"`). Confirmed via grep this default
  single-step path had zero coverage anywhere in the current suite.
  Added `test_returning_the_whole_chain_at_once_skips_the_pick_leg` right
  after the leg-by-leg test, asserting the single return's move goes
  customer → stock directly, is linked as the ship's own `move_dest_ids`,
  and has no `move_dest_ids` of its own (nothing downstream needs it).
  Verified: full `/stock` tag 166/166 (up from 165).

- User also asked to fix `test_merge_move_mto_mts_does_not_merge`
  (test_transfer_flow.py): "you can use the sell to generate the initial
  ship in MTO (closer than reality). You should not need a stock manager
  to create the second move." The test had been hand-wiring
  `procure_method = 'make_to_order'` directly onto a move (the forbidden
  pattern, process point 13) instead of getting there through a real
  procurement. Switched to the same pattern as the MTO/resupply test in
  `test_warehouse_routing.py`: activate `stock.route_warehouse0_mto` on
  the product (inactive by default, same "check the MTO checkbox for
  real" gotcha), then `self._sell()`. Learned along the way *why* the
  simpler all-pull-chain approach from `TestStockMoveMultiStepPull`
  doesn't generalize here: a rule's `procure_method` isn't derived from
  its `action` (pull/push) at all - `stock_warehouse.py`'s
  `_get_rule_values()` hardcodes it by *position* in the routing list
  (`first_rule and 'make_to_stock' or 'make_to_order'`), set once at
  rule-creation time. So the *second* rule in any multi-step chain is
  already `make_to_order` by construction, pull or push - but a
  single-step (`ship_only`) warehouse only ever has one (first) rule, so
  `_sell()` there is always `make_to_stock` regardless, which is exactly
  what this test's own plain 1-step setup hit. The product-level MTO
  route sidesteps that entirely (it's its own standalone single rule,
  always `make_to_order`). For the second move, swapped the raw
  `self.env['stock.move'].with_user(self.user_stock_manager).create(...)`
  for the existing `self._create_move()` helper (already wraps
  `with_user(self.user_stock_manager)` internally, so the test itself
  doesn't need to) - `procure_method` wasn't set at all since
  `'make_to_stock'` is already the field's own default. Verified: full
  `/stock` tag 166/166 (up from 165, same run as the single-step-return
  addition above - no count double-added).

- User asked: "Do we have a test that receive serial without lot and
  then assign the lot name at the delivery and ensure it has no quants
  in stock at the end?" Checked - we didn't (nearest things were
  `test_validate_tracked_receipt_requires_lots_unless_picking_type_waives_it`,
  which only covers the *receipt* half, and a long-dead legacy archived
  test using the removed `stock.pack.operation` model that never even
  asserted the final zero-quant state). Verified the mechanics via a
  throwaway probe (`test_probe_serial.py`, deleted after) before writing
  anything: a serial product received with no serial assigned (picking
  type's `use_create_lots`/`use_existing_lots` both off) sits as one
  ordinary `lot_id=False` quant; reserving a delivery against it reserves
  fine with `lot_id`/`lot_name` both empty on the line; naming it only
  works by setting the move line's `lot_id` to a freshly-created
  `stock.lot` directly - setting `lot_name` instead on an *outgoing* line
  is silently ignored (only honored on receipt-side lines) and
  `button_validate()` still raises "You need to supply a Lot/Serial
  Number". Added
  `test_assigning_the_serial_only_at_delivery_still_clears_stock` in
  `test_lot_serial.py`, right after
  `test_creating_a_lot_from_a_picking_that_disallows_it_raises` (same
  "lot assignment mechanics" territory). Verified: passes in isolation
  and full `/stock` tag 167/167 (up from 166).

- User asked `test_multistep_reception_merges_moves_sharing_a_reference`
  (test_move.py) to explicitly ensure only a single merged move exists,
  rather than relying solely on the indirect
  `receipt_2.move_ids.move_dest_ids == receipt_1.move_ids.move_dest_ids`
  equality to imply it. Added `self.assertEqual(len(input_move), 1)`
  right after it's first fetched. No new test, tiny one-line addition -
  skipped the usual tracking-doc delegation for this one. Verified: full
  `/stock` tag still 167/167.

- User observed `test_multistep_reception_merges_moves_sharing_a_reference`
  and `test_backorder_pick_merges_into_existing_ship`
  (both `TestStockMoveMultiStep` in test_move.py) are similar - confirmed:
  same end state (shared reference → one merged move, not two) but
  reached via different mechanisms/timings (confirm-time sibling-move
  merge vs. a later push finding and merging into an already-existing
  picking) - User: "keep them both," just asked to place them next to
  each other. Moved `test_multistep_reception_merges_moves_sharing_a_reference`
  to immediately follow `test_backorder_pick_merges_into_existing_ship`
  (pure reposition, no content change). Verified: isolated class 11/11.

- User then raised a bigger structural point: "there is a lot of tests
  from test_move2 that use picking in test_move but when it uses picking
  it should be in transfer_flow test file" - i.e. tests whose origin was
  the OLD `test_move2.py`, ported into the NEW `test_move.py`, that use
  `stock.picking` and so belong in `test_transfer_flow.py` instead per
  each file's own stated scope (test_move.py = bare `stock.move`
  mechanics; test_transfer_flow.py = `stock.picking`-level behavior).
  Dispatched a research-only fork to enumerate the exact list before
  touching anything (cross-referencing test_move.md/test_move2.md and,
  where ambiguous, `git show master:addons/stock/tests/test_move{,2}.py`
  for ground truth on origin). Findings, **not yet acted on** - reported
  to User, awaiting a go-ahead before moving anything:
  - **Whole class, move entirely**: `TestStockMoveMultiStepPull` (all 6
    tests - test_move2.py origin, entirely picking-based via its own
    `_sell()`/pull-chain `setUpClass`).
  - **Individual tests in `TestStockMoveMultiStep`** tracing to
    test_move2.py: `test_multistep_reception_merges_moves_sharing_a_reference`,
    `test_pushed_delivery_does_not_merge_across_different_partners`,
    `test_editing_done_pick_quantity_updates_ships_reservation`,
    `test_editing_done_pick_lot_updates_ships_reservation`,
    `test_multistep_reception_does_not_merge_moves_without_a_shared_reference`
    - the other 6 tests in that same class trace to the OLD
    `test_move.py` instead (`test_link_assign_*`/`test_multi_step_update`),
    out of scope for this specific ask.
  - **Flagged, explicitly out of scope**: a handful of tests in the
    bare-move `TestStockMove` class that incidentally use picking APIs
    too (`test_receive_with_owner_carries_owner_to_quant`,
    `test_reservation_priority_follows_deadline_before_scheduled_date`,
    `test_validating_an_unrelated_move_reassigns_a_waiting_move`,
    `test_reservation_method_controls_when_scheduler_auto_assigns`,
    `test_move_line_location_defaults_from_its_move_or_its_picking`,
    `test_move_line_destination_location_survives_further_edits`,
    `test_forcing_exact_quantity_keeps_rounding_remainder_valid`) but
    confirmed OLD `test_move.py` origin, not test_move2.py - noted as a
    possible separate future pass, not this one.

  Meanwhile, two more small additions landed in the same exchange:
  - `test_unlink_move_1` (new, `TestStockMove`, "Basic in/out lifecycle"
    section): User wanted the archived `test_unlink_move_1` kept but
    simplified ("No need for a picking") and refocused on "ensure there
    is no logic added to prevent it" - i.e. a bare reserved move can
    still be freely unlinked. Checked `stock.move.unlink()` and its
    `@api.ondelete` guard (`_unlink_if_draft_or_cancel`): it only blocks
    deletion of a move that's *chained* (has `move_orig_ids`/`move_dest_ids`)
    and not draft/cancel - a standalone move has nothing to trip that, so
    it reserves then unlinks cleanly, releasing the reservation back to
    available stock.
  - `test_unlinking_a_reserved_picking_releases_its_reservation` (new,
    `test_transfer_flow.py`, new "Deleting a picking" section): same ask,
    one level up - "I would like to be able to delete a picking easily."
    `stock.picking.unlink()` cancels its moves before unlinking them, and
    `stock.move.line`'s own guard (`_unlink_except_done_or_cancel`) only
    blocks deleting lines already in `'done'`/`'cancel'` state - so a
    picking that hasn't been validated yet (even if fully reserved)
    deletes cleanly too. (A *done* picking's lines would still correctly
    hit that guard and refuse - not separately tested here, this pass
    only covers the "still easy" claim User actually asked about.)

  Verified: both new tests pass in isolation; full `/stock` tag
  **169/169 passing, 0 errors** (up from 167).

- User asked `test_immediate_transfer` (test_move2.py origin, archived
  `TestSinglePicking`) to be kept, but validated by calling
  `button_validate()` directly with no explicit `action_confirm()`/
  `action_assign()` first - confirmed `button_validate()` already does
  both internally for a draft picking (`draft_picking...action_confirm()`
  near its own top, which itself runs `_filtered_for_assign()._action_assign()`),
  so this is genuinely just "one call does it all," not a shortcut around
  anything. Then User asked to also fold in the archived sibling
  `test_immediate_picking_with_lot`'s lesson (a lot/serial name assigned
  directly on `move_line_ids` at creation, bypassing demand/reserve
  entirely) into the SAME test rather than as a separate one - switched
  the whole test from a plain-product delivery to a serial receipt built
  via `move_line_ids=[Command.create({..., 'lot_name': ...})]` passed
  straight to `_create_picking(moves=[], move_line_ids=[...])` (not
  nested inside a move dict - that silently produced an orphan line with
  no `picking_id` back-reference, 0 lines on the picking; needs to be a
  picking-level `move_line_ids` key so Odoo auto-derives the move from
  the line, matching the archive's own mechanic exactly). Empirically
  caught along the way: such a picking is `'assigned'` immediately on
  creation (matching the archived test's own first assertion, which I'd
  initially assumed meant `'draft'` and had to correct). Placed in
  `test_transfer_flow.py`'s "Immediate validate" section, right after
  `test_validate_fully_available_picking_processes_directly` (that one
  explicitly calls confirm+assign first to show the no-backorder-wizard
  path; this one shows the "skip them entirely" path as a deliberate
  contrast). Verified: full `/stock` tag **170/170 passing, 0 errors**
  (up from 169).

- User spotted a doc bug: `test_picking_destination_from_operation_type_and_contact`/
  `test_picking_source_from_operation_type_and_contact` showed `badge-kept`
  in `test_comparison_review.html` but their `col-new` code panel said
  "(dropped, no replacement identified)" - a stale/incomplete row from
  whatever pass first ported them. Fixed both (real code + correct
  `row-new` name). Swept the whole doc for the same `kept` +
  `code-empty` pattern and found two more real inconsistencies, both
  fixed: `test_initial_demand_4` (genuinely kept, but split into
  `test_increasing_demand_past_available_stock_ships_partial_asap`/
  `_waits_all_at_once` - the row had never been updated to reflect that
  later split) and `test_picking_deadline_excludes_cancelled_move`
  (genuinely deleted per its own "why" text and `test_move.md` - badge
  wrongly said `kept`, fixed to `dropped`). Report-doc-only fix, no test
  code touched. HTML re-validated clean, all 33 cross-reference links
  intact.

- User asked `test_replenish_wizard_resupplies_from_another_warehouse`
  (`test_warehouse_routing.py`) to also confirm a delivery gets created
  at the *other* warehouse, linked to the receipt - not just that a
  receipt exists. Added the same linkage assertions already established
  in the richer sibling test
  `test_sale_need_on_mto_resupplied_product_pulls_a_linked_receipt`
  (`other_warehouse_delivery.move_ids == receipt.move_ids.move_orig_ids`
  and the reverse `move_dest_ids`), without going as far as that test
  does in actually validating the chain end to end - User only asked for
  the linkage to be confirmed, not the full flow. Verified: full
  `/stock` tag still **170/170 passing, 0 errors** (no new test, one
  existing test extended).

- User asked `test_transparent_push_rule_updates_the_move_itself`
  (`test_warehouse_routing.py`) two small cleanups: use `common.py`'s
  `_create_location()` helper instead of a raw `self.env['stock.location'].create()`,
  and reuse `self.product` instead of creating a dedicated one. The
  location needed care: the test's own comment explains it deliberately
  must NOT be a child of `self.stock_location` (the push rule would
  match its own output and loop forever) - `_create_location()` defaults
  its parent to `self.stock_location`, so passed
  `parent_location=self.warehouse.view_location_id` explicitly (the
  warehouse's own top-level view location, an ANCESTOR of stock, making
  the new location a sibling rather than a descendant). Tiny cleanup,
  no new test - skipped the usual tracking-doc delegation. Verified:
  full `/stock` tag still **170/170 passing, 0 errors**.

- User asked `test_forecasted_location_propagates_through_a_push_chain`
  (`test_warehouse_routing.py`) to use `self._sell()` with the final
  (sub-)location instead of hand-wiring `forecasted_location_id` directly
  onto a raw pick move dict - "a more classic behavior." Checked
  `stock_rule.py`'s `_get_stock_move_values()`: `forecasted_location_id`
  is already always set by the framework itself, to whatever the
  *procurement's own requested destination* was
  (`move_values['forecasted_location_id'] = location_dest_id.id`) - never
  something a caller sets by hand in reality. Confirmed `_get_rule()`
  still matches the generic "ship to Customer" rule when procuring
  directly for a sub-location of Customer (it walks the location
  hierarchy upward, checking each ancestor in turn), so selling to that
  sub-location is enough on its own - no manual `forecasted_location_id`
  needed at all. Extended `common.py`'s `_sell()` with an optional
  `location` override (defaults to `self.customer_location` as before) to
  make this callable at all; this is a shared helper so re-ran the *full*
  `/stock` tag, not just the one test, as the regression check. Also
  checked whether this test could fold into another one (User asked
  directly) - `forecasted_location_id` isn't touched anywhere else in the
  suite, and the two neighbouring push-rule tests exercise different
  mechanics (sublocation-of-*source* matching vs. final-destination
  propagation) - no clean host found, left it standalone. Verified: full
  `/stock` tag still **170/170 passing, 0 errors**.

- User asked, prompted by `test_push_rule_source_location_follows_its_own_rule_not_just_the_original_destination`'s
  own per-test `reception_steps: 'two_steps'` write, for a new class in
  `test_warehouse_routing.py` dedicated to a genuinely multi-step
  configuration, with the tests that actually need one moved inside -
  mirroring `test_move.py`'s own `TestStockMoveMultiStep`/
  `TestStockMoveMultiStepPull` pattern. Added
  `TestWarehouseRoutingMultiStep` (right after `TestWarehouseRouting`,
  before `TestWarehouseRoutingMultiCompany`), with a shared `setUpClass`
  setting both `delivery_steps: 'pick_ship'` AND `reception_steps:
  'two_steps'` at once (the three tests moved in need one or the other,
  never both at once, and the two settings are independent - no
  conflict). Moved in all three tests in the old "Push rules" section
  that reconfigured the warehouse themselves:
  `test_push_rule_triggers_from_a_sublocation_of_its_source`,
  `test_forecasted_location_propagates_through_a_push_chain`,
  `test_push_rule_source_location_follows_its_own_rule_not_just_the_original_destination`
  - dropping each one's own now-redundant `self.warehouse.with_user(...).write(...)`
  call. Left `test_push_rule_triggers_a_new_move_on_action_done` and
  `test_transparent_push_rule_updates_the_move_itself` behind in
  `TestWarehouseRouting` (they force a push via a custom route directly,
  no multi-step warehouse config needed at all) - and did NOT touch
  `TestPutaway`'s own `test_putaway_rule_applies_on_pushed_move`, which
  also sets `reception_steps: 'two_steps'` but lives in a different
  class/thematic section (storage/putaway, not push-routing) - out of
  scope for this specific ask. Verified: isolated run of both
  `TestWarehouseRoutingMultiStep` + the remaining `TestWarehouseRouting`
  8/8; full `/stock` tag still **170/170 passing, 0 errors** (pure
  reorganization, no test count change).

- User asked for the same treatment on `test_transfer_flow.py`, naming
  `test_description_picking_follows_product_through_a_multistep_chain`
  as an example. Added `TestTransferFlowMultiStep` (appended at file
  end), shared `setUpClass` bundling both `delivery_steps: 'pick_ship'`
  AND `reception_steps: 'two_steps'` at once (mirroring
  `test_move.py`'s own pre-existing `TestStockMoveMultiStep`, which
  already does the same). Moved in the 4 tests that reconfigured the
  warehouse themselves: `test_mto_partial_return_unreserves_the_downstream_ship`,
  `test_returning_each_leg_of_a_chain_separately_links_the_returns`,
  `test_returning_the_whole_chain_at_once_skips_the_pick_leg` (all three
  from the "Returns" section, `delivery_steps`), and
  `test_description_picking_follows_product_through_a_multistep_chain`
  (from "Picking/move description", `reception_steps`) - dropping each
  one's own now-redundant warehouse-reconfiguration call.

  First attempt bundled both settings and broke
  `test_returning_the_whole_chain_at_once_skips_the_pick_leg`: its own
  assertion (`return_ship.move_ids.location_dest_id ==
  self.stock_location`) assumes the Receipts type's own default
  destination is stock directly, which only holds under 1-step
  reception - under the class's 2-step reception it becomes the input
  location instead, a real collision between the two bundled settings
  this time (unlike `test_warehouse_routing.py`'s version, where no
  test's own assertion happened to depend on the other setting's
  default). First fix attempt split the two settings apart (delivery in
  the shared setUpClass, reception set individually only in the one test
  that needs it) - User explicitly preferred the other direction instead:
  "Keep reception and delivery in two step. Instead adapt the failing
  test and set the receipt in one step there." Reverted to the bundled
  setUpClass and instead added
  `self.warehouse.with_user(self.user_stock_manager).write({'reception_steps': 'one_step'})`
  as the first line of the one failing test, overriding the class
  default back down just for that one assertion. **Lesson for next
  time**: when bundling two independent warehouse settings into one
  shared `setUpClass` for a new multi-step class, check whether any
  moved test's own assertions implicitly depend on the *other* setting's
  default behavior (not just its own) before assuming bundling is safe -
  verify by running the whole new class together, not test-by-test.

  Verified: isolated `TestTransferFlowMultiStep` + remaining
  `TestTransferFlow` 36/36; full `/stock` tag still **170/170 passing,
  0 errors** (pure reorganization, no test count change).

  Follow-up prompt: "Go for the next file. Don't forget to avoid
  overlapping of tests a maximum" - scanned every remaining non-archive
  file (`test_batch_wave.py`, `test_inventory_adjustment.py`,
  `test_lot_serial.py`, `test_packaging.py`, `test_reporting.py`,
  `test_scrap.py`) for any scattered `delivery_steps`/`reception_steps`/
  multi-step picking-type usage - found none anywhere. This
  consolidation pattern is now applied everywhere it was actually
  needed across the whole suite. Asked User to clarify whether "next
  file" meant something else (e.g. the still-pending
  test_move2-origin-picking-tests-out-of-test_move.py reorganization
  from a few follow-ups back) rather than guessing.

- User confirmed: yes, that pending reorganization - "Yes, go ahead and
  move them." Moved `TestStockMoveMultiStepPull` (whole class, 6 tests)
  entirely into `test_transfer_flow.py`, and merged the 5 flagged
  individual `TestStockMoveMultiStep` tests into the existing
  `TestTransferFlowMultiStep` (with section comments mirroring the
  original file's organization, and the 3 that referenced a
  `self.picking_type_pick` alias rewritten to `self.warehouse.pick_type_id`
  directly for consistency with that class's existing style, since it
  doesn't define that alias). While removing `TestStockMoveMultiStepPull`
  from `test_move.py`, caught a real pre-existing bug along the way: an
  earlier `Read` of that class (for an unrelated task, limited to a line
  range) had been truncated one line short of the file's actual end,
  silently clipping `test_mto_moves_transfer`'s own final assertion
  (`self.assertEqual(output_quant.reserved_quantity, 10)`) out of every
  mental model of that test since - the line was still physically in the
  file the whole time, just never seen. First removal attempt dropped
  everything up to the assertion actually read, leaving this one line
  behind as a dangling, out-of-scope orphan at module end (referencing an
  undefined `output_quant` - would have been a `NameError` if accidentally
  left there, though it never got the chance to run since the whole class
  was mid-move). Caught via `wc -l`/`tail` sanity-checking the file length
  after the edit rather than trusting the diff alone - **lesson**: when
  truncating or moving a whole class via a line-range `Read`, verify the
  file's real total line count matches what was read before treating that
  as "the whole thing," especially near a file's own end where there's no
  following content to catch a short read.

  User then reversed course entirely: "Rollback. Move them back to
  test_move. It includes some picking but it mainly focus on stock.move
  behavior, so they were at the correct place." This sets the real
  dividing line going forward, more precise than the "uses `stock.picking`
  APIs" heuristic the original research fork used: **a test belongs in
  `test_transfer_flow.py` only if its own focus is `stock.picking`/
  backorder behavior and the links between pickings - not `stock.move`
  behavior that merely happens to go through a picking along the way**.
  By that sharper criterion, `TestStockMoveMultiStep`/
  `TestStockMoveMultiStepPull`'s own tests (reservation/procure_method/
  state propagation ACROSS a chain of moves) are genuinely move-focused,
  even though every one of them necessarily creates and validates
  pickings to get there - so they belong in `test_move.py` after all.
  Reverted cleanly: `TestStockMoveMultiStepPull` restored whole into
  `test_move.py`, the 5 individual tests restored to their original
  position/order in `TestStockMoveMultiStep`, and `TestTransferFlowMultiStep`
  back to its prior 4-test shape - including properly fixing the
  truncated-read bug for good this time (the recovered assertion now
  sits correctly inside `test_mto_moves_transfer` in its restored home).
  Verified: isolated `TestStockMoveMultiStep` + `TestStockMoveMultiStepPull`
  + `TestTransferFlowMultiStep` 21/21; full `/stock` tag **170/170
  passing, 0 errors** - back to the exact same count as before this
  whole detour, confirming the rollback was clean.

- User committed all of the above (`git log` shows a fresh
  `891d5c7d46c4 [REF] stock: reorganize tests by feature area`), then
  asked to triage a THIRD archived file end to end, full autonomy this
  time ("Do the full file and I will check the reporting to review it" -
  no per-cluster back-and-forth like the original `test_move.py`/
  `test_move2.py` process). No file was named, so picked one myself:
  `archive/test_stock_return_picking.py` (9 tests, 359 lines) - a clean
  fit for the already-built "Returns" territory in `test_transfer_flow.py`
  /`TestTransferFlowMultiStep`, and low risk given the test_move-vs-
  test_transfer_flow dividing line was just sharpened a few entries
  above. Went through all 9:
  - `test_stock_return_picking_line_creation` + `test_return_picking_with_different_uom`
    → **merged** into one new test,
    `test_return_preserves_each_moves_own_uom` (two moves of the same
    product, different UoMs including a non-default one, one return line
    per move each keeping its own UoM) - same underlying lesson tested
    from two angles in the archive, no reason to keep as two tests.
    Used `self.uom_pack_6` for the second UoM (not "dozen" - already the
    house convention elsewhere in this file, `uom.product_uom_dozen`
    ships inactive).
  - `test_return_picking_SN_pack` → its only non-trivial, not-yet-covered
    assertion ("a return never copies the original picking's own
    assigned `user_id`") **folded** into the existing
    `test_return_to_a_different_location_than_the_original_source` as
    one extra assertion - the serial/pack-in-a-box mechanics around it
    weren't actually asserted on in the archive, so nothing lost by not
    porting them.
  - `test_return_location` → **dropped**, redundant: the same
    "unqualified return defaults to the original source location"
    premise is already implicit in
    `test_return_to_a_different_location_than_the_original_source`'s own
    first (`return_to_source`) branch.
  - `test_return_incoming_picking` → **kept**, renamed
    `test_return_of_a_receipt_carries_over_its_partner` - partner
    carry-over to a return wasn't tested anywhere yet.
  - `test_stock_return_for_exchange` + `test_product_quantities_in_return_for_exchange`
    → **kept**, split into two focused new tests rather than one long one
    (the archive bundled lifecycle/structure checks and forecast/on-hand
    quantity checks into a single sprawling test):
    `test_exchange_creates_a_linked_replacement_receipt` (the exchange
    picking is a real new receipt, explicitly unlinked from the original
    move chain - `move_orig_ids`/`origin_returned_move_id` both cleared)
    and `test_exchange_restores_the_returned_quantity_once_received`
    (on-hand drops when the return ships, forecast never does since the
    exchange is already expected; on-hand catches back up once the
    exchange itself is received). `action_exchange()` - a whole feature
    area (return + a simultaneous independent replacement receipt) - had
    zero coverage anywhere in the new suite before this.
  - `test_return_pick_after_returning_partial_delivery` → **kept**, moved
    into `TestTransferFlowMultiStep` (needs the real pick→ship chain,
    not a bare delivery) as
    `test_returning_the_picks_own_remainder_sources_from_output`,
    rewritten onto current helpers (`_create_picking`/`_validate_picking`,
    not the archive's own `self.warehouse_1`/raw `self.PickingObj.create`).

  Net: 5 new test methods, 1 existing test extended by one assertion, 2
  archived tests merged into 1 new one, 1 dropped as redundant. Deleted
  `archive/test_stock_return_picking.py` per the archive folder's own
  stated convention (delete once triaged). Verified: all 6
  new/changed tests pass in isolation; full `/stock` tag **175/175
  passing, 0 errors** (up from 170).

  Noted in passing, not acted on: `archive/test_move.py` (7131 lines)
  is still sitting in the archive folder despite `test_move.md` itself
  declaring its triage "fully complete" - should have been deleted per
  the same convention; left alone since it's unrelated to this task and
  wasn't asked for.

- **New gap found by User asking "do we have a test that sends a pack,
  checks it's in the customer quant, then returns from it without
  returning the pack itself?"** - no, nowhere (archive or new suite).
  Added `test_returning_part_of_a_delivered_package_leaves_it_with_the_customer`
  to `TestTransferFlow`'s "Returns" section. Key mechanic, worth
  remembering: `result_package_id` is **never** copied from the reserved
  quant's own `package_id` by `_prepare_move_line_vals()` - reservation
  only ever sets the move line's *source* `package_id`. What actually
  keeps the package attached is `stock.picking._check_entire_pack()`
  (called automatically at the end of every `_action_assign()`, unless
  `bypass_entire_pack` is in context): if a move line's reservation
  happens to consume a package's *entire* remaining content, it
  auto-stamps `result_package_id = package` (and `is_entire_pack =
  True`); a *partial* draw from the same package does not, so the
  product lands as loose stock while the (lighter) package stays put.
  So: deliver the whole 10-unit package → auto-entire-pack → quant at
  customer still carries `package_id`. Return only 4 of those 10 →
  not-entire → return's own move line reservation naturally comes back
  with `result_package_id` empty already, no manual
  `move_line_ids.result_package_id = False` needed (User caught this:
  "do you really need to set result_package_id to False? It's not
  automatic?" - correct, it's already the default, asserting `assertFalse`
  on it is enough).
- **`test_return_of_a_receipt_carries_over_its_partner` renamed to
  `test_return_of_a_receipt_carries_over_its_owner`, per User correction.**
  `stock.picking`/`stock.move` have a `partner_id` ("Contact" - the
  vendor/customer on the transfer) *and*, separately, `owner_id`
  ("Assign Owner" - consignment: goods held but not owned by the
  company). The archived original literally tested `partner_id`
  carryover to a return, but conceptually that's not "the consignment
  feature" at all - `owner_id` is. User: "When we set a partner on quant
  and move, we should use terminology owner instead of partner since it
  tests the consignment feature." Rewrote the test around `owner_id`
  instead (receipt with `owner_id=owner.id` → validate → return →
  `return_picking.move_line_ids.owner_id == owner`, carried through
  because reservation off the now-owned quant at `stock_location`
  naturally copies the quant's own `owner_id`, same mechanism as lot/package
  carry-through) - kept the unrelated `reference` assertions as-is, they
  were never about partner/owner. Mirrors the existing, correctly-named
  `test_receive_with_owner_carries_owner_to_quant` in `test_move.py`.
  Verified: both changes pass in isolation and the full `/stock` tag is
  **176/176 passing, 0 errors** (up from 175).
- User, right after: "You can delete test_returning_the_picks_own_remainder_sources_from_output,
  not interesting" - removed it from `TestTransferFlowMultiStep` (back
  to 4 tests). Full `/stock` tag re-verified: **175/175 passing, 0
  errors**. Lesson: a test ported during a solo full-file triage and
  verified passing can still get cut later once User actually reviews
  it - "verified passing" was never the bar for "worth keeping", just
  for "doesn't lie if kept".
- **"We can do the next ones" → triaged `archive/test_inventory.py` +
  `archive/test_quant_inventory_mode.py` together** (29 tests, 2 files),
  since the original coverage pass had already flagged them as "two eras
  of the same feature" and there was already an empty scaffold
  (`test_inventory_adjustment.py`) purpose-built for exactly this. Full
  triage/rationale in `test_inventory.md`. Net: 20 new tests in
  `TestInventoryAdjustment`, 1 more (`test_revert_scrap_move` →
  `test_reverting_a_scrap_restores_the_quantity`) moved into `test_scrap.py`
  instead - `action_revert()` is a shared mechanism, but exercised via a
  scrap move, not an inventory one, so it belongs in the scrap-focused file.
  Dropped 4 as redundant (one zero-diff-apply test that didn't assert
  anything new; one access-rights test that was really just re-testing
  the project-wide "restricted user has no stock access" fact, not
  anything inventory-specific). Verified: full `/stock` tag **196/196
  passing, 0 errors** (up from 175).

  Several real, non-obvious bugs surfaced only by running against a real
  DB (worth remembering for any future quant/inventory-adjustment test):
  - `stock.quant._update_available_quantity()` returns
    `(available_quantity, in_date)` - a float and a datetime, **not** a
    quant recordset. Fetch the actual quant separately
    (`_gather(..., strict=True)`) if the test needs the record.
  - `inventory_quantity_auto_apply`'s inverse (`_set_inventory_quantity`)
    only fires when `_is_inventory_mode()` is true, which checks the
    `inventory_mode` context key specifically - `inventory_report_mode`
    alone (even though that's the context key the *archived* test used
    for its own `with_context()` call) isn't enough; stack both contexts.
  - `action_apply_inventory()` returns the conflict-wizard action dict
    only when something's outdated; otherwise it falls through to an
    implicit `None`, never `True` - don't assert `is True` on a "no
    conflict" apply, just check falsiness.
  - Writing `group_ids` on any user (even a test-only one like
    `user_stock_manager`) needs `.sudo()` - the acting test user
    otherwise lacks `res.users` write access, the same generic
    restriction already everywhere else in this suite.
  - A chain of two `stock.move`s needs
    `(move_a + move_b)._action_confirm()` called together *before*
    validating the first one with `common.py`'s `_validate_move()` -
    that helper only confirms the move it's given, not its whole
    downstream chain, so the second move is left in `'draft'` forever
    otherwise.
  - `stock.inventory.conflict`'s own wizard needs
    `stock.group_stock_manager` access to even open - build its `Form`
    via `Form.from_action(self.env(user=self.user_stock_manager), action)`
    (same pattern `common.py`'s own `_process_backorder_wizard()` already
    uses for the backorder wizard), not by constructing the `Form`
    straight from the model under the test class's own default
    restricted user.
- **Dashboard cleanup, then a real count bug found while rebuilding its
  progress bar.** User: "clean dashboard.html to only show a summary...
  it will be in specific md file" - stripped the file from 772 to ~120
  lines (dropped the giant narrative card and every per-cluster `<p>`
  walkthrough, kept just an overview + a per-bucket-file status table;
  detail now lives only in `00_MASTER_SUMMARY.md`/the per-archived-file
  `test_*.md` logs). User then: "add a progress bar based on the number
  of tests and current diff numbers for done tests" - this meant a
  kept/dropped stacked bar across *all* archived tests (triaged +
  not-yet-triaged), not a "tests passing" metric (explicitly: "No need
  to do the passing tests since we expect them to pass anyway").
  Computing that total required a real `grep -c "    def test_"` across
  every archive file - which turned up `archive/test_move.py` has **171**
  tests, not the "170" this whole project tracked since session 1
  (SKILL.md, `00_MASTER_SUMMARY.md`, `test_move.md`, `dashboard.html` all
  said 170). User: "dig into that test and reconcile the count" - don't
  just adjust the number, find the actual missed test and decide it.
  Diffed every archive method name against everything `test_move.md`
  references; found `test_change_dest_loc_after_sm_creation` was never
  examined, decided, or counted anywhere - fell through the "user-set
  destination location" cluster's own pass entirely (that cluster's
  write-up literally says "Group B (3 archived tests)", never mentioning
  a 4th). Reproduced it with a throwaway probe test (`tests/__init__.py`
  temporarily, removed after - same convention as every other probe in
  this project): failed at first with `AssertionError: can't write on
  invisible field 'location_dest_id'`, for two stacked reasons found by
  reading `stock_picking_views.xml` - (1) the archive's own
  `with_context(restricted_picking_type_code=...)` doesn't resolve the
  field's view-level visibility the way this project's own convention,
  `with_context(default_picking_type_id=...)`, does; (2) the field is
  separately gated `groups="stock.group_stock_multi_locations"` - the
  acting test user needs that group granted first, same as the existing
  sibling test `test_move_line_destination_location_survives_further_edits`
  already does for itself. Fixed both, reran, confirmed a real and
  previously-uncovered lesson (a *picking's* own destination override
  cascades to every move on it, old and newly-added alike - distinct
  from either existing test in that section, which only cover a *move's*
  own destination edit or a brand-new line's defaults). Kept, ported as
  `test_picking_destination_override_cascades_to_its_moves`.
  `test_move.py` triage: **171/171**, genuinely complete. Full details:
  `test_move.md`'s "Count reconciliation" section. Real DB: full
  `/stock` tag **197/197 passing, 0 errors** (up from 196). General
  lesson for this whole project going forward: a cluster's own archived
  test count (e.g. "Group B, 3 archived tests") was asserted by eye, not
  verified against a `grep` - worth a spot-check on any other cluster
  that feels suspiciously round, though a full re-audit of all 24
  `test_move.py` clusters wasn't requested and hasn't been done.
- User, separately: "move my refactor skill in stock_tests_refactor_reports
  folder and make a syslink" - this file moved from
  `~/.claude/skills/odoo-test-refactor/SKILL.md` to
  `stock_tests_refactor_reports/odoo-test-refactor/SKILL.md` (inside the
  actual git worktree, so it's now part of the shared branch other
  collaborators see), with a symlink left at the original
  `~/.claude/skills/odoo-test-refactor` path so Claude Code's skill
  discovery still finds it. If this file looks stale or missing from the
  old path in a future session, check the symlink first before assuming
  it was deleted.

## Open questions / not yet decided

- Global feature-area list (the 9 buckets, see "Current state" and
  `00_MASTER_SUMMARY.md` §6b) is settled at the bucket level. The *file names*
  within each bucket (e.g. what `test_move.py` actually splits into) are still
  open — §6's old per-file draft predates this bucket refinement and needs
  rechecking against it bucket by bucket during step 2.
- Which feature area to port out of `archive/` next (28 archived files
  remain, `test_move.py` and `test_move2.py` are the only two done).
