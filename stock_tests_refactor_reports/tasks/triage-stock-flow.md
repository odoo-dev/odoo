---
id: triage-stock-flow
title: Triage archive/test_stock_flow.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 1 Transfer flow
size: 41 tests / 2944 lines
touches: tests/test_transfer_flow.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_stock_flow.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_stock_flow.md` in the reports folder.

## Notes
- Picking-level behaviour goes to `test_transfer_flow.py`; a test whose focus is `stock.move` behaviour stays in `test_move.py` even if it goes through a picking (decision `move-vs-transfer-flow-dividing-line`).
- Multi-step tests go in `TestTransferFlowMultiStep` (decision `multi-step-classes`).

## Where I stopped
(not started)
