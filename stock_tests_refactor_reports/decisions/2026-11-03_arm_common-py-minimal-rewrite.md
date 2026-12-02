---
id: common-py-minimal-rewrite
date: 2026-11-03
by: arm
status: active          # active | superseded
superseded-by:
source: history 01, history 02
---
**Decision.** `common.py` is a from-scratch rewrite on `BaseCommon` (not `ProductCommon`/`ProductVariantsCommon`), with one product per tracking type (`product`, `product_lot`, `product_serial`) built through `_create_product()`, no `categ_id`.

**Why.** The first attempt trimmed the archived `TestStockCommon` and kept too much; `ProductCommon` pulls in pricelists, variant groups and a second product stock tests never need.

**How to apply.** "Minimal" means rewrite, not trim. Add a fixture or helper only when a ported test calls it (SKILL.md point 5); the deliberately-not-added list is in STATE.md.
