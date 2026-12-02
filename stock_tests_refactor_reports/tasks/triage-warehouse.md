---
id: triage-warehouse
title: Triage archive/test_warehouse.py + test_stock_location_search.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 7 Warehouse/routing
size: 23 + 3 tests / 1056 lines
touches: tests/test_warehouse_routing.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_warehouse.py` and `archive/test_stock_location_search.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_warehouse.md` in the reports folder.

## Notes
- `TestWarehouseRoutingMultiStep` already bundles `pick_ship` + `two_steps`.

## Where I stopped
(not started)
