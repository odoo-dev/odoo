---
id: default-test-user-is-stock-user
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01
---
**Decision.** A test class runs as a regular Inventory user via `_test_user_groups = ('stock.group_stock_user',)`; a single test needing more uses `@users(...)`.

**Why.** Scenarios should hold at the access level real users have, without decorating every method.

**How to apply.** `common.py` helpers still elevate internally, whatever the acting user.
