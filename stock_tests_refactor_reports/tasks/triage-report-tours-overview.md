---
id: triage-report-tours-overview
title: Triage archive/test_report_tours.py + test_overview_graph.py
kind: triage
status: in-progress
owner: arm
since: 2026-12-14
updated: 2026-12-29
bucket: 8 Reporting
size: 3 + 3 tests / 161 lines
touches: tests/test_reporting.py, tests/test_web.py, tests/test_transfer_flow.py, tests/test_lot_serial.py, tests/test_inventory_adjustment.py, tests/stock_tests.md, static/tests/tours/stock_picking_tour.js, static/tests/reports/stock_forecasted.test.js, static/tests/helpers.js, static/tests/{widgets,views,reports}/ (JS tests reorganized 2026-12-14)
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_report_tours.py` and `archive/test_overview_graph.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_report_tours.md` in the reports folder.

## Where I stopped
2026-12-14 (arm): `archive/test_report_tours.py` done, 3/3 (see `test_report_tours.md`):
2 Python tests in `TestReporting` and 1 Hoot file `static/tests/reports/stock_forecasted.test.js`.
The archived file and `static/tests/tours/stock_report_tests.js` are deleted.
`helpers.js` gained the ProductReplenish (with a `default_get` mirroring
the server's), ReportStockQuantity, StockRoute and StockWarehouse ServerModels.
Uncommitted, together with the earlier Hoot conversion work in the same working tree.

Also 2026-12-14 (arm, owner's requests): JS tests reorganized into
`static/tests/{widgets,views,reports}/`; mock-echo assertions rewritten; tours covered by
Hoot deleted (+ their Python wrappers in test_lot_serial.py / test_inventory_adjustment.py);
the detailed-operations tour kept and moved to `tests/test_web.py` (`TestStockTours`), its
Hoot copy deleted. Decision `tours-vs-hoot`. Guide: new "Client tests" section.

2026-12-29 (arm): reports updated for review of the JS tests (`test_js.md`, history 45).
The JS changes are still uncommitted and not reviewed.

Next: triage `archive/test_overview_graph.py` (3 tests), then set `done`.
