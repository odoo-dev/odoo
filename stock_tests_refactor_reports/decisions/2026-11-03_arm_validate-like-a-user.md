---
id: validate-like-a-user
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01
---
**Decision.** Validation goes through what a user does: `_validate_picking()` = confirm -> assign -> optional quantities -> `button_validate()` -> backorder wizard. Never write `picked = True` by hand; `_validate_move()` only replicates `stock.picking._pre_action_done_hook()`'s own condition because a bare move has no other path to `picked`.

**Why.** Arnold pushed back twice; tracing every auto-set path showed the hook is the only one.

**How to apply.** No `picked` writes in new tests unless `picked` is what the test is about.
