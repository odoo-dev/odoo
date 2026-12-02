---
id: drop-view-acl-smoke-tests
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 08, history 11, history 25
---
**Decision.** Defensive "a user can open this view" smoke tests with no stock behaviour and no historical bug behind them are dropped from the stock suite. The product-view one became `product`'s `TestProduct.test_product_user_access`.

**Why.** They do not test stock behaviour; one generic check in the owning module is enough.

**How to apply.** Before dropping, say so; if the owning module lacks the check, propose adding it there.
