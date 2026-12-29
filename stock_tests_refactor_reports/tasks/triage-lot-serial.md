---
id: triage-lot-serial
title: Triage archive/test_stock_lot.py + test_generate_serial_numbers.py
kind: triage
status: open
owner:
since:
updated: 2026-12-29
bucket: 6 Serial/Lot
size: 10 + 13 tests / 996 lines
touches: tests/test_lot_serial.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_stock_lot.py` and `archive/test_generate_serial_numbers.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_lot_serial.md` in the reports folder.

## Notes
- `product_expiry` imports `test_generate_serial_numbers` (cross-addon, leave it broken for now).
- `test_lot_serial.py` already has one test from a *different* task (`triage-quant`, history 39):
  `test_returning_and_re_receiving_the_same_serial_does_not_raise` (from `archive/test_quant.py`,
  moved here since it's fundamentally about serial mechanics around returns). Not part of this
  file's own two archived files - don't re-triage it, it's already decided.

- Keep the `action_generate_lot_line_vals` tests in mind first: the `test_generate_serial_1/2` tours are now
  Hoot tests that mock this method, so naming and splitting lots has no active test in `stock` until this
  task is done (`test_js.md`, point 1).

## Where I stopped
(not started)
