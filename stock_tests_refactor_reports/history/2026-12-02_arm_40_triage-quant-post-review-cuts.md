---
who: arm
when: 2026-12-02
scope: task triage-quant, owner's review pass over the solo triage (history 36-39) - cuts, an overlap check, a demo-data-ref fix, and a file move
tags: triage-quant done, post-review, overlap check, product.category, categ_id, packaging_reserve_method, removal_strategy_id, test_comparison_review, test_packing
source: this session
---

Owner reviewed the solo `triage-quant` pass (history 36-39, 258/258 at the
time) and worked through it live, test by test. Full updated detail:
`test_quant.md`; this entry is the narrative. Final state: **251/251,
0 errors**.

## Cuts (owner-driven, one at a time)

- `test_writing_location_on_a_duplicated_serial_quant_raises` - dropped
  outright. Owner doesn't want the duplicated-serial-relocation usecase
  protected.
- `test_writing_package_false_on_an_inventory_mode_quant_raises_unless_unpacked`
  - dropped outright, same reasoning (clear-package-in-inventory-mode
  usecase).
- `test_quant_created_by_a_transfer_is_not_marked_inventory_set` +
  `test_inventory_diff_quantity_stays_unset_after_a_normal_receipt` - merged
  into one test, `test_quant_created_by_a_transfer_is_not_marked_as_an_inventory_count`:
  same receipt setup, same quant, both assertions fit together.
- `test_to_date_quantity_ignores_consigned_stock` - dropped. On inspection
  the ported test never actually exercised consignment filtering: it
  checked `qty_available` at a `to_date` set to *before the receipt even
  happened*, which is `0` regardless of the `owners` filter. Renamed the
  now-consignment-free "In-date & consignment tracking" section to just
  "In-date tracking" (in `test_inventory_adjustment.py`, `test_quant.md`,
  `stock_tests.md`, and `test_comparison_review.html`'s cluster).
- `test_reserve_quantity_rounds_to_uom_precision_under_full_packaging` -
  dropped. Tested nothing specific: `packaging_uom_id` was set to the
  product's own base UoM, not an actual packaging, so the assertion held
  trivially either way.

An overlap-check fork pass (asked to re-check every new test from this
task against every other one for redundant setup/assertions, the same
judgment call the owner was making live) found one more real candidate -
`test_update_available_quantity_returns_the_new_total_and_sets_in_date` /
`test_update_available_quantity_sets_in_date_for_a_tracked_quant` share the
exact same `(new_total, in_date)` assertion, the second just adds
`lot_id=` - flagged as a merge candidate but not yet acted on (owner's
call to make). Everything else it checked (availability mechanics, CRUD &
constraints, merging & history, relocate wizard, `_action_done` caching,
the one `test_lot_serial.py` test) came back clean - distinct setup/
assertions, no redundancy.

## A real bug found while addressing a different concern

Owner: don't use `self.env.ref('product.product_category_goods')` in the
two packaging-reserve-method tests - it's a demo/data-only category that
could be removed, and "we just don't need any category for those tests".
Removing the ref and mutating `self.product.categ_id` directly broke all
5 affected tests (`AssertionError: 10.0 != 6`, `3 != 12`,
`stock.package() is not true`, ...). Root cause, found by reading
`product.template`'s own field definition: `categ_id` has **no**
model-level default (no `required=True`, no default function) - the
`self.product` fixture in `common.py` never sets one, so
`self.product.categ_id` is simply `False`. Writing a category-level field
(`removal_strategy_id`, `packaging_reserve_method`) onto an empty
recordset is a silent no-op, not an error - exactly the kind of failure
this project's SKILL.md point 24 already warns about for a different
field (missing `lot_id=`/`package_id=` on `_gather(strict=True)`), same
shape: a filtered-down/empty recordset that looks like it should have
worked. Fixed by creating a dedicated `product.category` per test instead
of either the demo ref or the shared default - new general gotcha added
to STATE.md.

## File move

Owner: move the whole least-packages removal-strategy cluster (4 tests +
its two private helpers, `_set_least_packages_strategy`/
`_generate_packaged_stock`) from `test_move.py` to `test_packing.py` -
it's inherently package-centric (whole-package preference, A*-search over
package combinations), so it belongs with the rest of the packaging tests
rather than the general moves file. Moved as a new "Removal strategy:
least-packages" section on `TestPacking`; re-verified on a real DB in its
new home (`/stock:TestPacking`, 7/7 passing) before and after.

Along the way, also clarified `_generate_packaged_stock`'s own call
signature: the original `(package_size, count)` tuple pairs were
ambiguous at the call site (owner: "is it 5 pack of 10 or 5 unit 10
times?"). Switched to explicit keyword dicts,
`{'qty_per_package': ..., 'package_count': ...}`, plus a `loose_qty=`
keyword for the no-package portion instead of a `(False, n)` sentinel
pair - same behavior, unambiguous to read.

## Verification

Every cut/fix/move was verified on a real DB before moving to the next
(targeted `--test-tags` runs against the specific affected tests), then
the whole `/stock` tag re-run from scratch after all of it:
**251/251, 0 errors**. Final counts: `test_inventory_adjustment.py` 61
tests, `test_move.py` 96 tests (`TestStockMove` 78 + `TestStockMoveMultiStep`
11 + `TestStockMoveMultiStepPull` 7), `test_packing.py` 7 tests
(`TestPacking`), `test_lot_serial.py` 8 tests.

Note on full-suite runs in this sandbox: `--test-tags /stock` alone pulls
in `web`'s `hoot`-tagged JS unit-test suite too (it's `CrossModule`, so it
runs regardless of the module filter) - that suite needs a real browser
this sandbox doesn't have and hangs indefinitely. Added `-hoot` to the
tag spec (`--test-tags "/stock,-hoot"`) for every verification run this
session; also note `--log-level=warn` suppresses the
`odoo.tests.result` summary line entirely when all tests pass (it's only
logged at `WARNING` when `testsRun == 0`, `INFO` on a clean pass, `ERROR`
on failure) - use at least `--log-level=info` (or
`--log-handler=odoo.tests.result:INFO`) to actually see the "N failed, 0
error(s) of M tests" line on a successful run.

## Wrap-up

All tracking docs updated and re-synced: `STATE.md` (count + two new
gotchas), `00_MASTER_SUMMARY.md`, `dashboard.html` (kept/dropped tallies
and per-file counts), `test_quant.md` (per-test dispositions + totals),
`tasks/triage-quant.md`, `addons/stock/tests/stock_tests.md` (scope
descriptions for `test_move.py`/`test_packing.py`), and
`test_comparison_review.html` (every affected row's badge/code/file
pointer updated, re-verified for unique ids and a clean parse after each
batch of edits). `triage-quant` stays `done`; nothing left open from this
review pass except the one flagged merge candidate, which is the owner's
call to make.
