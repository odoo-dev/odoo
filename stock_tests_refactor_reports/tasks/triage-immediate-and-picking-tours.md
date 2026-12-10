---
id: triage-immediate-and-picking-tours
title: Triage archive/test_immediate.py + test_picking_tours.py
kind: triage
status: done
owner: arm
since: 2026-12-04
updated: 2026-12-04
bucket: 1 Transfer flow
size: 2 + 4 tests / 206 lines
touches: tests/test_move.py, tests/test_lot_serial.py, tests/test_inventory_adjustment.py, tests/test_transfer_flow.py
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_immediate.py` and `archive/test_picking_tours.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_immediate.md` in the reports folder.

## Notes
- `test_transfer_flow.py` already has an "Immediate validate" section (history 10, 29).
- Tours: check the JS side (`static/tests/tours/`) before dropping anything.

## Where I stopped
**Done.** Claimed and triaged solo in one pass (owner: "You can already
start the full cluster"). Neither archived file's content stayed in
`test_transfer_flow.py` alone - SKILL.md point 23 (model-level placement
beats the task's own initial guess) put things in 4 different files:

- `test_immediate.py`'s 2 tests → `test_move.py` (`stock.move`/
  `stock.move.line` mechanics, not transfer-flow): one merged into the
  existing `test_show_quant_and_lot_fields_depend_on_picking_type_lot_settings`
  (the consumable-product angle), one ported as
  `test_adding_a_move_line_to_a_draft_move_marks_it_assigned` (a real bug
  caught on the first real-DB run and fixed - see history 43).
- `test_picking_tours.py`'s 4 tour tests, all still backed by live JS tours
  (`static/tests/tours/stock_picking_tour.js`), split by model across 3
  files, each in a new dedicated `HttpCase` class (first tour tests in this
  refactor - see decision `tour-tests-get-their-own-httpcase-class`):
  `test_lot_serial.py` (`TestLotSerialTour`, 2 tests), `test_inventory_adjustment.py`
  (`TestInventoryAdjustmentTour`, 1 test), `test_transfer_flow.py`
  (`TestTransferFlowTour`, 1 test - the only one that stayed where the task
  originally pointed).

Full detail: `test_immediate.md`. Full history: 43. `archive/test_immediate.py`
and `archive/test_picking_tours.py` both deleted (`git rm`).

Full `/stock` tag verified: **284/284, 0 errors**. Nothing left open on this
task.
