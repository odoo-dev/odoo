---
who: arm
when: 2026-12-02
scope: task triage-quant, cluster A (available quantity mechanics) of archive/test_quant.py
tags: _get_available_quantity, _update_available_quantity, allow_negative, strict, child_of, sudo, _unlink_zero_quants, test_inventory_adjustment, test_move, view location, ValidationError
source: this session
---

Claimed `triage-quant` (68 tests / 1921 lines across `TestStockQuant` and
`TestStockQuantRemovalStrategy`). Did a quick clustering pass (10 clusters,
A-J), then the full diff pass on cluster A (available quantity mechanics, 20
tests) with the owner. Full detail, test-by-test: `test_quant.md`.

- **4 dropped outright**, each for a concrete, verified reason rather than a
  guess: `get_available_quantity_9`/`increase_4` claim to test "a demo user
  with restricted access rights" - false premise, both
  `_get_available_quantity` and `_update_available_quantity` do
  `self = self.sudo()` as their first line (read in `stock_quant.py`), so
  they succeed for *any* authenticated user regardless of group.
  `increase_3`/`decrease_3` are dead code: each creates a brand-new, empty
  `stock.location`, then searches for a pre-existing quant *at that
  just-created location* and `skipTest()`s if none found - structurally
  impossible to find one, so they always self-skip, not just "without demo
  data" as their own docstring claims.
- **First draft over-consolidated.** Folded the 6 small
  `test_get_available_quantity_1..6` into one test walking through the
  shared formula incrementally. Owner's correction: "keep
  test_get_available_quantity_* separate since they are simple but test
  basic and essential feature." Split back into 6 separate, clearly-named
  tests. Promoted to SKILL.md point 22: the consolidation instinct is for
  genuinely duplicate archived tests, not for a family of small, distinct,
  foundational scenarios that each deserve to fail independently and be
  found by name.
- **A real, verified bug in my own assumption**, caught by the real-DB run
  rather than assumed away: ported `increase_available_quantity_5` as "a
  sublocation's quant is independent of its parent's" - failed
  (`2.0 != 1`). `_get_gather_domain()`'s non-strict branch uses
  `location_id 'child_of' location_id.id`, so a parent location's available
  quantity aggregates every sublocation's stock by default; `strict=True` is
  what isolates the exact location. Rewritten as
  `test_get_available_quantity_aggregates_sublocations_unless_strict`,
  asserting the real (and more interesting) behavior instead.
- **One archived test's own docstring was stale relative to current code**,
  verified with a throwaway probe before writing anything (not assumed):
  `decrease_available_quantity_4` claims decreasing to 0 *deletes* the
  quant. Probed on a real DB: it doesn't - the row survives at `0`/`0`.
  `_unlink_zero_quants()`'s own docstring explains why: deletion used to
  happen inline, moved to a separate deferred batch op for performance
  (each unlink was invalidating the cache). Rewritten as
  `test_update_available_quantity_quant_survives_reaching_zero`, asserting
  the actual current behavior.
- **Placement corrected twice by the owner, same turn as the diff pass**:
  first placed the whole cluster in `test_move.py`'s `TestStockMove`
  (reasoning: moves are the biggest consumer of quant mechanics) - owner:
  "put the quant mechanics in test_inventory. stock.quant in general make
  reference to the inventory now." Moved the whole section (13 tests) to
  `test_inventory_adjustment.py`'s `TestInventoryAdjustment` instead -
  `stock.quant`'s own model-level home, regardless of which feature
  exercises it most. Owner then: "it would be great to have simple unit
  tests that check the base at the beginning of file" - placed the section
  as the file's very first one (before "Applying an adjustment"), not
  wherever felt topically closest. Both corrections promoted to SKILL.md
  point 23. Verified before and after the move (same test bodies, so a
  format check more than a behavior one): full `/stock` tag 211/211, 0
  errors both times.
- **Net**: 20 archived tests -> 13 new tests (4 dropped, 4 merged into 2
  paired tests, 2 merged into 1 paired test, 6 kept standalone per the
  owner's "don't consolidate essential simple tests" call, 3 kept standalone
  renamed/simplified/corrected).
- **Remaining on this task**: clusters B-J (48 tests) not yet triaged -
  reserved quantity mechanics, in-date/consignment tracking, tracking/lot/
  serial quant behavior, CRUD/creation basics, relocate/adjust via quant,
  package merging/unpacking, removal strategy (all of
  `TestStockQuantRemovalStrategy`), caching, misc singles.
