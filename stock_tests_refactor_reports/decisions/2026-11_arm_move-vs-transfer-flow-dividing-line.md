---
id: move-vs-transfer-flow-dividing-line
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 29
---
**Decision.** A test belongs in `test_transfer_flow.py` only if its focus is `stock.picking` / backorder behaviour and links between pickings. `stock.move` behaviour that merely goes through a picking stays in `test_move.py`.

**Why.** A move of the test_move2-origin tests to `test_transfer_flow.py` by "uses a picking" was rolled back: "It includes some picking but it mainly focus on stock.move behavior".

**How to apply.** Place by the test's focus, not by the APIs it calls.
