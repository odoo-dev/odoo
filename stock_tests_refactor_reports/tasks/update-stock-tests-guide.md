---
id: update-stock-tests-guide
title: Bring addons/stock/tests/stock_tests.md back in line with the code
kind: cleanup
status: open
owner:
since:
updated: 2026-12-02
bucket:
size: small (one doc)
touches: addons/stock/tests/stock_tests.md
blocked-by:
when:
---
## Goal
The shipped guide (read by everyone, humans and AI agents) has drifted from the test files. Make it describe what is there now.

## Notes
Found 2026-12-02 (still true at that date):
- lists `test_multicompany.py`, which no longer exists (multi-company routing now lives in `TestWarehouseRoutingMultiCompany`, `test_warehouse_routing.py`);
- says `TestWarehouseRouting` is "not yet filled in": it has tests;
- misses `TestWarehouseRoutingMultiStep` and `TestWarehouseRoutingMultiCompany`;
- misses the `common.py` helpers `_create_procurement` and `_sell`.

Audience rule applies (SKILL.md): the guide is for the whole team, no session/triage vocabulary in it. Re-check against `ls`, `grep '^class '` and `common.py` when picking this up; other triage tasks may have moved things since.

## Where I stopped
(not started)
