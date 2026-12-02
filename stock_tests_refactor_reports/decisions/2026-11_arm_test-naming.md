---
id: test-naming
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 01, history 25, history 27, history 28
---
**Decision.** Test names describe the scenario: no trailing `_product`; storable is implicit, name only the exception (`non_storable`); `lot`/`serial`, not `lot_tracked`. Classes take a `TestStock` prefix where a plain name could collide (`TestStockMove`). An archived name is kept when it directly names the targeted flow (`test_mto_to_mts`), details going to the docstring. No mass rename back to archived names.

**Why.** Arnold's corrections across several clusters; "I like the fact to directly see the targeted flow".

**How to apply.** SKILL.md points 12 and 14 cover "reservation" and sublocation naming.
