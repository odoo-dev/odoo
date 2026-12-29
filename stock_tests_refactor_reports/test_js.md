# JS tests of `stock` — review log

Every JS test of `addons/stock/static/tests/`, before and after the refactor. Old and new code side by
side: `test_comparison_review.html`, first entry of the index ("JS tests"). The rules behind it: decision
`tours-vs-hoot`.

"Before" is `7309196777f2`, the commit the branch starts from. "After" is the working tree: the Hoot
files are **not committed yet**.

| | Before | After |
|---|---|---|
| Hoot test files | 6 | 6 |
| Hoot tests | 12 | 18 |
| Tours | 9 | 1 |

## Tours (9)

| Tour | Now | Where |
|---|---|---|
| `test_generate_serial_1` | Hoot | `widgets/generate_serial.test.js` |
| `test_generate_serial_2` | Hoot | `widgets/generate_serial.test.js` |
| `test_inventory_adjustment_apply_all` | Hoot | `views/stock_quant_list.test.js` |
| `test_forecast_replenishment` | Hoot (2 tests) | `reports/stock_forecasted.test.js` |
| `test_stock_route_diagram_report` | Python | `test_reporting.py`, `test_route_diagram_report_shows_warehouse_locations` |
| `test_context_from_warehouse_filter` | Python | `test_reporting.py`, `test_warehouse_search_filter_mixing_names_and_ids` |
| `test_stock_picking_batch_sm_to_sml_synchronization` | Python (amahm, `test_batch_wave.md`) | `test_batch_wave.py`, `test_batch_transfer_quantity_and_details_stay_in_sync` |
| `test_add_new_line_in_detailled_op` | **still a tour**, steps unchanged | `tours/stock_picking_tour.js`, run by `test_web.py` (`TestStockTours`) |
| `test_basic_stock_flow_with_minimal_access_rights` | **dropped** | see point 2 below |

## Hoot tests that already existed (12)

11 kept, 1 dropped. The hand-written models are replaced by the server's field definitions
(`mock_server/mock_models/`, one file per model as in `product`, registered by `helpers.js`). The shared
records and `create...()` helpers are in `common.js`, the counterpart of `common.py`. The inventory list
tests write their own small list; `generate_serial` and `stock_forecasted` still load the real view.

| Old file | New file | Tests | What changed |
|---|---|---|---|
| `counted_quantity_widget.test.js` | `views/stock_quant_list.test.js` | 3 → 3 | The old tests checked a difference computed by an onchange written in the test. They now check that the row can be applied. The edit to 40.5 is dropped. |
| `popover_widget.test.js` | `widgets/popover_widget.test.js` | 1 → 1 | Uses `stock.package.json_popover`. Also checks the default icon and colour. |
| `stock_kanban_dashboard.test.js` | `views/stock_picking_type_kanban.test.js` | 3 → 3 | Same tests, only the model changed. |
| `inventory_report_list.test.js` | `views/stock_quant_list.test.js` | 3 → 3 (+ 1 from a tour) | Real quant fields instead of a `person` list, small list written in each test. Desktop only now, also ran on mobile before. The inventory list's real view is no longer loaded by a Hoot test. |
| `forecasted_details.test.js` | `reports/stock_forecasted.test.js` | 1 → 2 (+ 2 from a tour) | Opens the real report and checks the merged cells, instead of an empty template and an internal variable. |
| `stock_traceability_report_backend.test.js` | `reports/stock_traceability_report.test.js` | 1 → 1 | "Rendering with no lines" dropped: it read back a mocked empty answer. New test on unfolding a line. |

## To check in review

1. **Lot and serial generation has no active server test in `stock`.** The Hoot tests mock
   `action_generate_lot_line_vals`. The Python tests of that method are in
   `archive/test_generate_serial_numbers.py` and `archive/test_stock_lot.py`, which never run. The deleted
   tours covered it end to end. Task `triage-lot-serial` closes the gap.
2. **Access-rights tour.** It was added by a42c8a46e104, after basic stock users got access errors opening
   the delivery list and form. The Python suite runs as a plain `stock.group_stock_user` and opens the
   transfer form that way, but not the list view. Does the list need a Python test?
3. **Forecast report.** Processing the Replenish wizard does not reload the report. The Hoot tests lock this
   in, although `ForecastedButtons._onClose` looks inverted (`test_report_tours.md`).
4. **Traceability report.** The "No operation made on this lot." message is no longer tested.

## Verification

2026-12-29, new database with only `stock` and its dependencies, real browser:

- `--test-tags /stock` 285/285, 0 errors, nothing skipped (283 Python tests, the tour included, plus the desktop and mobile Hoot runs);
- Hoot `@stock`: 18/18 on desktop, 10/10 on mobile (the other 8 are desktop only).

Same day, after `common.js` and the simpler `defineRealView`: Hoot `@stock` again 18/18 on desktop and 10/10
on mobile, with `stock` alone and with the modules extending the views the tests load (`mrp`,
`mrp_subcontracting`, `product_expiry`, `purchase_stock`, `stock_account`). The Python tests were not rerun.
