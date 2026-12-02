---
id: owner-not-partner-for-consignment
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 30
---
**Decision.** Tests about goods held for someone else use `owner_id` and the word "owner", not `partner_id`.

**Why.** Arnold: "When we set a partner on quant and move, we should use terminology owner instead of partner since it tests the consignment feature."

**How to apply.** `owner_id` is on picking / move line / quant, not on `stock.move`: use a picking.
