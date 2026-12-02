---
id: multi-step-classes
date: 2026-11
by: arm
status: active          # active | superseded
superseded-by:
source: history 06, history 29
---
**Decision.** Tests needing a multi-step warehouse live in a `<File>MultiStep` class whose `setUpClass` sets both `delivery_steps: pick_ship` and `reception_steps: two_steps`. A test that needs the other default overrides it itself (e.g. back to `one_step`) instead of splitting the class.

**Why.** Arnold: "Keep reception and delivery in two step. Instead adapt the failing test".

**How to apply.** When bundling, run the whole class together: a moved test may depend on the other setting's default.
