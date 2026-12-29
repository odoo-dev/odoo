---
who: arm
when: 2026-12-29
scope: reports only - JS tests added to the review page, summary, dashboard, STATE; no test changed
tags: test_js.md, test_comparison_review.html, Hoot, tours, action_generate_lot_line_vals, minimal_access_rights
source: this session
---
Owner: "update all the review and report files with js tests, in order to easily review".

- New log `test_js.md`: all 12 old Hoot tests and 9 old tours, and where each one went.
- `test_comparison_review.html`: new "JS tests" section (first index entry) and a section for
  `test_report_tours.py`. The 4 picking tour rows now show the tour steps and the current Hoot code or
  `test_web.py`. Row columns fixed (the "why" text wrapped under the wrong column).
- Counts re-measured from the files: 418/709 archived tests decided, `test_batch_wave.py` is 32 tests (the
  reports still said 30, from before history 42).
- Points found for the reviewer are in `test_js.md`. The main one: generating lots and serials has no
  active server test in `stock` until `triage-lot-serial`.

Left as is, not JS: 8 Python rows of the review page are out of date (5 in `test_batch_wave.py`, 2 in
`test_inventory_adjustment.py`, 1 in `test_move.py`).

Runs: `--test-tags /stock` 285/285, 0 errors, nothing skipped (283 Python tests, the tour included, plus the desktop and mobile Hoot runs). Hoot `@stock`: 17/17 on desktop, 9/9 on mobile (the other 8 are desktop only).

Same day, on the owner's review:
- mock models split into `static/tests/mock_server/mock_models/`, one file per model as in `product`;
  `stock_test_helpers.js` renamed to `helpers.js`.
- `forecast detail sameDocument receipt date` rewritten as 2 tests on the real report: no more patched
  template, `patchWithCleanup` (deprecated) or internal variable. Each checked by breaking the source.
- Hoot `@stock` after that: 18/18 on desktop, 10/10 on mobile.
- `defineRealView` simplified (owner: "Go for the simpler version").
- `counted_quantity_widget.test.js` merged into `stock_quant_list.test.js`, records and list written in
  each test, no more setup function (owner).
- New `static/tests/common.js`: shared data and helpers with the names of `common.py` (owner). Used by
  `stock_quant_list`, `generate_serial` and `stock_forecasted`.
- `product.replenish` mock: `default_get` returns `uom_id` only when asked, as the server does.
- Found: `product_expiry/tests/test_generate_serial_numbers.py` imports
  `stock.tests.archive.test_picking_tours`, which no longer exists: its tests can't load.
- Cleanup (owner: "remove everything that is not used"): unused data and helpers dropped from `common.js`
  (`createPicking`, picking types, pack of 6, customer location), mock models `ir.sequence` and
  `stock.inventory.adjustment.name` deleted, "(tour: ...)" and `archive/` mentions removed from the tests.
  `stock_lot` and `stock_route` look unused but keep the lot and route fields in the real views.
