---
id: rename-test-packaging-to-test-packing
date: 2026-12-02
by: arm
status: active          # active | superseded
superseded-by:
source: history 36
---
**Decision.** `tests/test_packaging.py` (class `TestPackaging`) is renamed `tests/test_packing.py` (class `TestPacking`).

**Why.** Arnold: "rename test_packaging to test_packing to avoid confusion between package and packaging" — the file is entirely about `stock.package` / `action_put_in_pack()`, nothing to do with `product.packaging`.

**How to apply.** Renamed with `git mv` (preserves history) and `tests/__init__.py`'s import updated to match. Checked project-wide for stray references first: `sale_stock` has an unrelated, same-named `test_packaging.py` genuinely about `product.packaging` tours — left untouched. Bucket 3's target file in STATE.md updated to `test_packing.py`.
