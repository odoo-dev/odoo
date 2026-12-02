---
id: moves-always-have-a-picking-type
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01
---
**Decision.** `_create_move()` always sets `picking_type_id` (in/out/internal inferred from the locations), and tests do not call `_action_assign()` right after `_action_confirm()` on a receipt.

**Why.** Real moves always have one; without it a tracked move cannot resolve `lot_name`. Confirm already reserves (receipts bypass reservation; other types default to `at_confirm`).

**How to apply.** Delivery-side explicit assigns were left as they were (task `idea-delivery-side-action-assign`).
