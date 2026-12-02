---
id: multi-company-tests-by-topic
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 24
---
**Decision.** There is no `test_multicompany.py` in the new layout: a multi-company test goes in its topic file, in a `<Topic>MultiCompany` class (e.g. `TestWarehouseRoutingMultiCompany`).

**Why.** The scaffold's only candidate belonged to replenishment; Arnold asked to move it and delete the file.

**How to apply.** Grant `company_ids` to `cls._test_user` in `setUpClass`, never to `cls.env.user`.
