---
who: arm
when: 2026-11 (undated)
scope: dashboard.html reduced to a summary + progress bar; archive/test_move.py count corrected 170 -> 171
tags: dashboard, progress bar, count, 171, test_change_dest_loc_after_sm_creation, test_picking_destination_override_cascades_to_its_moves
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 3253-3299; "User" = arm
---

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
