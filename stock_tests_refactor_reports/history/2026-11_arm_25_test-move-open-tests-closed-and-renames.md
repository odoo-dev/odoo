---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py: the 6 open/deferred tests decided; test_move_reservation.py -> test_move.py, TestStockMove; product view ACL test moved to product
tags: test_out_3, test_past_quantity, test_availability_at_date, test_product_tree_views, test_product_user_access, test_move_line_compute_locations, picked, rename, TestStockMove
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2094-2281; "User" = arm
---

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

