---
id: triage-reports
title: Triage archive/test_report.py + test_report_stock_quantity.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 8 Reporting
size: 37 + 10 tests / 2855 lines
touches: tests/test_reporting.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_report.py` and `archive/test_report_stock_quantity.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_report.md` in the reports folder.

## Notes
- `test_report_quantity_1..4` and all of `test_report_stock_quantity.py` test the same `report.stock.quantity` feature: merge candidate (00_MASTER_SUMMARY.md §4).
- `TestReporting` is still empty; `TestDeliverySlipReport` holds the delivery-slip tests.

## Where I stopped
(not started)
