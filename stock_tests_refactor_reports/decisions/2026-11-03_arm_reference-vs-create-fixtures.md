---
id: reference-vs-create-fixtures
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01
---
**Decision.** Reference existing data with `quick_ref()`/`env.ref()` for test-only records (`stock.test_warehouse`, `base.test_company`) and for foundational data whose breakage would be loud (`supplier_location`, `customer_location`, `uom_unit`); create your own copy of regular data a test could quietly alter (`uom_pack_6`).

**Why.** `quick_ref()` does no existence check: a deleted record only surfaces later as `MissingError`, far from the cause. Arnold reverted creating the partner locations: "nothing work if he edit it anyway".

**How to apply.** Before adding a `.create()` in `setUpClass`, look for a `tests/data/` fixture; before a `quick_ref()`, ask whether a test could plausibly edit or delete that record.
