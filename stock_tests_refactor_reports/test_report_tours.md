# `archive/test_report_tours.py` — triage log

Test-by-test record for this archived file (3 tests, all browser tours from
`static/tests/tours/stock_report_tests.js`). Owner's request (2026-12-14):
"Can you move the report tour to hoot. And why do we need 3 tests for this
report?" Answer: they aren't 3 tests of one report but 3 unrelated features
that happen to start from the product list. Two are server-side and became
Python tests; only the third is client logic and became a Hoot test. The tour
file and the archived file are both deleted.

`archive/test_overview_graph.py` (same task) is **not triaged yet**. The other JS tests: `test_js.md`.

## `archive/test_report_tours.py` (`TestStockReportTour(HttpCase)`, 3 tests)

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_stock_route_diagram_report` | **kept (rewritten as a Python test)** | `test_route_diagram_report_shows_warehouse_locations` (`test_reporting.py`, `TestReporting`) | Product → "View Diagram" wizard → print `stock.report_stock_rule`. All the logic is server-side (wizard defaults, `_get_report_values`, QWeb). The client part is a button and a dialog. The new test fills the wizard with `Form`, checks `print_report()`'s action and renders the report HTML with `_render_qweb_html`. Dropped from the original: the product variants (only there to force the wizard to show its variant selection, a UI detail) and the archiving of every product (demo-data isolation the new base class doesn't need). |
| `test_context_from_warehouse_filter` | **kept (rewritten as a Python test)** | `test_warehouse_search_filter_mixing_names_and_ids` (`test_reporting.py`, `TestReporting`) | Guards fix 39838512887d: the search view's Warehouse filter puts names and ids mixed in `search_warehouse`, and the server crashed parsing it. A server-side parsing bug, so a Python test with `search_warehouse=['foo', A.id, B.id]`: it checks `qty_available` counts only A and B (3 + 5, not the 7 in the class's own warehouse), and that the forecast report values compute with that context. |
| `test_forecast_replenishment` | **kept (Hoot)** | `static/tests/reports/stock_forecasted.test.js`: 2 tests (discard / process the Replenish dialog) | Guards fix ebc4f6b6e5d4: a client-side infinite loop between `ForecastedButtons._onClose` and the report reload. Genuinely client logic, so a Hoot test on the mock server: real `stock.view_product_replenish` arch, mocked `get_report_values` and `launch_replenishment`, counts reloads through `stock.warehouse` `search_read`. Mutation-checked: with the pre-fix `_onClose`, both tests fail. |

## Found along the way

- `ForecastedButtons._onClose` (`res?.special || !res?.noReload || reloadReport()`)
  reloads the report **only** when `noReload` is true. So processing the
  Replenish wizard never reloads the report (the new order doesn't show until a
  manual refresh). It looks inverted. The Hoot test asserts today's behavior
  (no loop, no reload) and doesn't encode a fix. Reported to arm; not a test
  refactor matter.
