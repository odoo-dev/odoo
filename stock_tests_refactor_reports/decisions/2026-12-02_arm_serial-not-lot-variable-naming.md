---
id: serial-not-lot-variable-naming
date: 2026-12-02
by: arm
status: active          # active | superseded
superseded-by:
source: history 36
---
**Decision.** A `stock.lot` record created for a `product_serial` (serial-tracked) product is named `serial`/`serial1`/`serial2`/... in test code, never `lot` — including the record's own `name` field (`'serial1'`, not `'lot1'`). `lot`/`lot1`/`lot2` stays reserved for genuinely `product_lot` (batch-tracked) scenarios.

**Why.** Arnold: "when you create a lot for a product tracked by serial number, use the naming serial rather than lot" — `stock.lot` is one model for both, but "lot" and "serial" mean different things to a reader; mixing them makes a test harder to scan for which tracking mode it's exercising.

**How to apply.** Applied retroactively across every file touched so far: `test_move.py`, `test_lot_serial.py`, `test_scrap.py`, `test_inventory_adjustment.py`. Complements decision `test-naming` (which covers test *method* names, e.g. `lot`/`serial` suffixes — this one covers in-body variable/record naming).
