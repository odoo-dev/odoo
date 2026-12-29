---
id: tours-vs-hoot
date: 2026-12-14
by: arm
status: active
superseded-by:
source: conversation 2026-12-14 (Hoot conversion of the stock tours)
---
## Decision
- Client code is tested with Hoot on the mock server: `models.ServerModel` (fields fetched
  from the server), only records and server answers mocked. Records and the view are
  written in the test, with the shared data and helpers of `common.js` ("create the records
  and the view in the tests to make them easy to read", 2026-12-29); `defineRealView` when
  the test is about a real view. Files live in `static/tests/{widgets,views,reports}/`, views named
  `<model>_<view type>`.
- Tests must assert what the client does, never just read back a mocked answer
  ("Ensure that all tests are useful and not just base on a mock answer").
- Tours are kept only for flows too complex to mock, checking the backend state:
  "move back stock_move_form.test to a tour since the behavior is very complex and it
  uses a lot of different object. Also checking backend state make more sens".
  Only `test_add_new_line_in_detailled_op` remains, run from `tests/test_web.py`
  (`TestStockTours`): "keep test_web that will call the tests with tour".
- Tours already covered by Hoot are deleted ("they don't have an added value"):
  `test_generate_serial_1/2`, `test_inventory_adjustment_apply_all`, and the 3 report tours.
- Server logic behind a client feature (report values, context parsing) and access rights
  are tested in Python ("access right should be backend and not frontend").

## Why
Tours are slow, flaky and only check what's on screen; most of the stock client logic is
reachable with mocks. A flow combining many records and server calls (detailed operations)
would need a mock re-implementing the server, which tests the mock, not the product.

## How to apply
New client test → Hoot in the matching folder. A tour only if the mock would have to
re-implement server logic; then its Python test owns the data and the final assertions.
