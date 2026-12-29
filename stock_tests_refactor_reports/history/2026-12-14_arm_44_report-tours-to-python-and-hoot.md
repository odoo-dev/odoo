---
who: arm
when: 2026-12-14
scope: triage-report-tours-overview: archive/test_report_tours.py (3/3); test_overview_graph.py not started
tags: test_stock_route_diagram_report, test_context_from_warehouse_filter, test_forecast_replenishment, test_route_diagram_report_shows_warehouse_locations, test_warehouse_search_filter_mixing_names_and_ids, stock_forecasted.test.js, search_warehouse, _onClose, noReload, ProductReplenish, default_get, Hoot
---
Owner asked to move the report tours to Hoot and why there were 3. They test 3 unrelated
features. Per the owner's earlier stance ("access right should be backend and not frontend"),
server-side logic went to Python and only client logic to Hoot. Full log: `test_report_tours.md`.

- Route diagram → Python test (wizard `Form` + `_render_qweb_html`). First draft errored:
  `TestReporting` had no `_test_user_groups` (AccessError on `stock.rules.report`), and
  `warehouse_ids` isn't in the wizard view with a single warehouse (the field is gated on
  multi-warehouse), so the test asserts the default instead of setting it.
- Warehouse filter context → Python test on `qty_available` + forecast `get_report_values`
  with `search_warehouse=['foo', A.id, B.id]`.
- Forecast replenishment → Hoot, 2 tests, mutation-checked against the pre-fix `_onClose`.
  The mock `product.replenish` needed a `default_get` (product/uom/quantity/date), otherwise the
  dialog can't save. Found: `_onClose` reloads only when `noReload` is true, so processing the
  wizard never reloads the report. Reported, not fixed.

Runs: `/stock` 286/286; Hoot `@stock` desktop 18 passed, mobile 12 passed, `check_suite` ok.
Tour file `stock_report_tests.js` and `archive/test_report_tours.py` deleted.
