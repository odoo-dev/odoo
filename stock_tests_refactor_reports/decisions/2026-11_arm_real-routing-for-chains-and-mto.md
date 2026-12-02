---
id: real-routing-for-chains-and-mto
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 06, history 26, history 27, history 28
---
**Decision.** Chained moves come from real routing (warehouse steps, push/pull rules), MTO from a real procurement (`_sell()` / `_create_procurement()` after activating `stock.route_warehouse0_mto`). The all-pull "rigid process" lives in `TestStockMoveMultiStepPull`'s `setUpClass`, not in a helper. The archived `create_pick_ship` / `create_pick_pack_ship` factories are never recreated.

**Why.** Hand-wired chains asserted behaviour real flows do not have (SKILL.md point 13). "Instead of using a method `_make_delivery_fully_pull` use a new class with a specific setup".

**How to apply.** When a scenario does not map onto real routing, confirm the mechanics empirically, then ask.
