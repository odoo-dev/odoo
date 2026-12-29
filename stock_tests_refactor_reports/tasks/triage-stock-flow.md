---
id: triage-stock-flow
title: Triage archive/test_stock_flow.py
kind: triage
status: open
owner:
since:
updated: 2026-12-29
bucket: 1 Transfer flow
size: 40 tests left of 41
touches: tests/test_transfer_flow.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_stock_flow.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_stock_flow.md` in the reports folder.

## Notes
- Picking-level behaviour goes to `test_transfer_flow.py`; a test whose focus is `stock.move` behaviour stays in `test_move.py` even if it goes through a picking (decision `move-vs-transfer-flow-dividing-line`).
- Multi-step tests go in `TestTransferFlowMultiStep` (decision `multi-step-classes`).

- The access-rights tour (`test_basic_stock_flow_with_minimal_access_rights`) is already dropped. Open
  question: a Python test opening the transfer list as a basic stock user (`test_js.md`, point 2).

## Where I stopped
(not started)
