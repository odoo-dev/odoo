---
id: no-sudo-use-stock-manager
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01, history 31
---
**Decision.** No `sudo()` in `common.py` or in test bodies: `user_stock_manager` carries `stock.group_stock_manager`, `product.group_product_manager` and `base.group_system`, and code that needs rights uses `with_user(self.user_stock_manager)`.

**Why.** Arnold: "don't do sudo in the test, use the manager for it instead".

**How to apply.** Exception kept: writing `group_ids` on a user needs `sudo()` (no `res.users` write access otherwise).
