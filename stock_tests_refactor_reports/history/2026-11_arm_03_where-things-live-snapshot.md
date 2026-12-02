---
who: arm
when: 2026-11 (undated)
scope: snapshot of the new file layout and of the reports folder (dashboard, comparison review, deleted research reports)
tags: layout, reports, dashboard.html, test_comparison_review.html, 00_MASTER_SUMMARY, test_multicompany.py deleted, test_move.md vs test_move.py
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 490-568; "User" = arm
---

## Where things live (stock specifics)

- Branch `master-tests-stock-ref-arm`, checked out in `<REPO>` (see Step 0).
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
- In-repo guidance doc (committed, this is plan step 3's deliverable):
  `addons/stock/tests/stock_tests.md` — structure, conventions, and the helper API,
  written for both human developers and AI assistants adding a new stock test. Keep
  it in sync whenever `common.py`'s helper API or the file layout changes.
- Analysis reports (NOT committed, scratch only — untracked at the repo root):
  `<REPORTS>` (`<REPO>/stock_tests_refactor_reports/`) — rewritten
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

## Log, continued

