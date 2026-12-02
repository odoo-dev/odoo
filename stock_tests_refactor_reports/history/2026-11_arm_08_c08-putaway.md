---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 8: putaway (test_putaway_1..9, smart button)
tags: putaway, TestPutaway, test_warehouse_routing, shelf_1, child_loc, category, package type, smart button
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 773-883; "User" = arm
---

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
