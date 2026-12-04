# `stock` tests refactor — state

Global, slow-moving facts about the `addons/stock/tests` refactor (branch `master-tests-stock-ref-arm`).
Read by the `odoo-test-refactor` skill right after Step 0. Kept short on purpose (≤ ~150 lines):
it is read whole by every session of every contributor.

| What | Where |
|---|---|
| Who works on what, what is left, handoff notes | `tasks/*.md` — print the board with `odoo-test-refactor/board.sh` |
| Why something is the way it is | `decisions/*.md` (one per decision) |
| What happened, session by session | `history/*.md` (one per session/cluster; never read whole, see SKILL.md "Recall") |
| Test-by-test fate of an archived test | the per-archived-file triage logs (`test_move.md`, `test_move2.md`, `test_inventory.md`, ...) |
| Helper API of `common.py` | `<GUIDE>` (`addons/stock/tests/stock_tests.md`) §"Helper API in `common.py`" — the public copy, not duplicated here |

Counts below are snapshots: re-check against the files and a `grep` before relying on them.

## Snapshot (2026-12-04)

- **Archived files fully triaged**: `test_move.py` (171/171 — file still to delete, task
  `delete-archive-test-move`), `test_move2.py`, `test_stock_return_picking.py`, `test_inventory.py` +
  `test_quant_inventory_mode.py`, `test_batch_picking.py` + `test_wave_picking.py` + `test_auto_waving.py`
  (deleted, history 37), `test_quant.py` (68/68, deleted — task `triage-quant` done). The other 22
  archived files are open tasks.
- Last full run: `--test-tags /stock` **279/279, 0 errors**. Confirmed on a real DB right after
  rebasing `arm`'s `triage-quant` work (history 40-41, 247/247 on its own — an extended owner review
  pass that kept finding more to cut after the suite was already green: 8 tests dropped outright
  across several rounds, 2 merged into one, and 2 dropped exact-string assertions in the GS1 barcode
  tests restored after being caught on review) onto `amahm`'s batch & wave work (history 37,
  228/228 on its own) - that gave 277/277. The rebase also needed a `test_comparison_review.html`
  fix: both tasks had independently picked the `m6` id prefix for their new cluster section -
  `triage-quant`'s renamed to `m9` to avoid the collision. Several follow-up edits to
  `test_batch_wave.py` landed at 279: split `test_validate_a_batch_with_nothing_picked` (a
  `subTest(cancel_backorder)` loop) into two distinct tests (+1), dropped
  `test_batch_form_confirms_its_draft_pickings` (no extra value over the other batch tests) (-1),
  renamed `test_batch_estimated_shipping_weight_and_volume` to match this suite's naming convention
  and swapped its one-off `product_a`/`product_b` for the common `self.product`/`other_product`
  (no count change), and split both remaining `subTest` loops in `TestBatchWaveAuto` into four
  distinct tests (+2): `test_picking_is_auto_batched_once_ready` →
  `test_picking_joins_a_batch_once_stock_arrives` +
  `test_picking_joins_a_batch_once_a_partial_quantity_is_set_by_hand`, and
  `test_unpicked_picking_is_auto_batched_again_after_batch_validation`'s manual branch →
  `test_unpicked_picking_stays_unbatched_after_manual_batch_validation`. `test_batch_wave.py` has no
  `subTest` calls left anywhere. The count drifts a little between runs for reasons unrelated to the
  refactor; what matters is 0 failed / 0 errors.
- Contributors so far: `arm` (everything up to 2026-11, plus 2026-12-02/04 batches reconciled onto
  the skill split and the full `triage-quant` pass plus its owner review round — history 36, 38-41),
  `lase` (the 2026-12-02 skill split and this layout), `amahm` (batch & wave, history 37). In
  migrated `history/` and `decisions/`, "User" means `arm`.

## New layout (`addons/stock/tests/`)

| File | Classes | Scope |
|---|---|---|
| `common.py` | `TestStockCommon(BaseCommon)` | shared fixtures + helpers, grown on demand |
| `test_move.py` | `TestStockMove`, `TestStockMoveMultiStep`, `TestStockMoveMultiStepPull` | `stock.move` / `stock.move.line` behaviour, even when it goes through a picking |
| `test_transfer_flow.py` | `TestTransferFlow`, `TestTransferFlowMultiStep` | `stock.picking` / backorder behaviour, links between pickings, returns |
| `test_warehouse_routing.py` | `TestWarehouseRouting`, `TestWarehouseRoutingMultiStep`, `TestWarehouseRoutingMultiCompany`, `TestPutaway` | routes, push/pull rules, replenishment, putaway |
| `test_scrap.py` | `TestScrap` | scrap (second file of bucket 2) |
| `test_inventory_adjustment.py` | `TestInventoryAdjustment` | quant availability mechanics (first section - owner's call: `stock.quant` in general belongs here, not in `test_move.py`), quant counts, apply, conflicts |
| `test_lot_serial.py` | `TestLotSerial` | lot/serial assignment mechanics |
| `test_packing.py` | `TestPacking` | packages |
| `test_reporting.py` | `TestReporting` (empty), `TestDeliverySlipReport` | reports, delivery slip |
| `test_batch_wave.py` | `TestBatchWave`, `TestBatchWaveAuto` | manual batches and waves, auto batch and auto wave |
| `archive/` | — | pre-refactor files, never imported, never run; deleted once triaged |

Placement rules: decisions `move-vs-transfer-flow-dividing-line`, `multi-step-classes`,
`multi-company-tests-by-topic`.

## Buckets → archived files → tasks

| # | Bucket | Target file | Open tasks |
|---|---|---|---|
| 1 | Transfer flow | `test_transfer_flow.py` | `triage-stock-flow`, `triage-immediate-and-picking-tours` |
| 2 | Moves & reservation | `test_move.py`, `test_scrap.py` | `triage-move-lines` |
| 3 | Packaging | `test_packing.py` (renamed from `test_packaging.py` — decision `rename-test-packaging-to-test-packing`) | `triage-packing` |
| 4 | Batch & wave | `test_batch_wave.py` | `triage-batch-wave` |
| 5 | Inventory adjustments | `test_inventory_adjustment.py` | — (fully triaged) |
| 6 | Serial/Lot | `test_lot_serial.py` | `triage-lot-serial` |
| 7 | Warehouse, routing, replenishment | `test_warehouse_routing.py` | `triage-warehouse`, `triage-proc-rule`, `triage-old-rules`, `triage-replenish-orderpoint` |
| 8 | Reporting & dashboards | `test_reporting.py` | `triage-reports`, `triage-report-tours-overview` |
| 9 | Multi-company | by topic | `triage-multicompany` |
| — | no bucket, per test | by topic | `triage-product`, `triage-robustness` |

File names inside a bucket are not final (task `decide-bucket-file-names`).

## `common.py`: deliberately NOT added

Add any of these only once a ported test calls it (SKILL.md point 5):
`gather_relevant`; `TestStockBatchCommon` (the batch & wave port didn't need it); `create_pick_ship` / `create_pick_pack_ship` (never — decision
`real-routing-for-chains-and-mto`); `_make_delivery_fully_pull` (replaced by `TestStockMoveMultiStepPull`);
named products beyond `product` / `product_lot` / `product_serial`; `_update_inventory` (call
`stock.quant._update_available_quantity()` directly).

## Shared report files

- `00_MASTER_SUMMARY.md`, `dashboard.html`, `test_comparison_review.html` aggregate every task: on a merge
  conflict, take either side and regenerate from the triage logs and the test files. Never hand-merge.
- A per-archived-file triage log (`test_<file>.md`) belongs to the task triaging that file.

## Gotchas verified on a real DB

One line each; the history entry has the full story. Add new ones here only if they matter beyond one task.

- Tracked move without `picking_type_id`: `lot_name` is never resolved to a lot (01).
- Confirm already reserves: receipts bypass reservation, other types default to `at_confirm` (01).
- `quick_ref()` does no existence check; a deleted record fails later as `MissingError` (01).
- `_gather(product, loc, strict=True)` requires an EXACT match on `lot_id`/`package_id`/`owner_id`
  too, not just product+location - omitting one that the quant actually has (e.g. after changing its
  lot or package) silently narrows the domain to "that field = False" and returns empty/wrong, not an
  error. Bit this project repeatedly (13, 36, 39) - always pass every one of those four that the quant
  in question actually carries, whenever `strict=True` is used (13).
- Don't set a move's `date` inside a nested `move_ids` create command; write it after creation (21).
- Multi-company in `setUpClass`: grant `company_ids` to `cls._test_user`, not `cls.env.user` (24).
- `Form(record, view=<xmlid>)` works with kanban/list views too (25).
- `owner_id` is not a `stock.move` field; use a picking (26).
- `move.lot_ids` is only on `stock.view_move_form`, not in the picking's operations popup (26).
- `stock.picking.type.copy()` shares the sequence: pass a distinct `sequence_code` (26).
- A push rule whose destination sits under its own source loops forever (26).
- A push-created move only exists after its origin's `_action_done()`; it is never `waiting` (26).
- `stock.route_warehouse0_mto` ships inactive: activate it before putting it on a product (27).
- A rule's `location_dest_id` is the route's final destination; an all-pull chain must narrow it per hop (27).
- `procure_method` of a warehouse rule comes from its position in the route, not from pull/push (28).
- A new return move has `product_uom_qty = 0`; a return from a customer bypasses reservation, so the lot is set by hand (28).
- `_create_return()` returns the whole chain in one step to Receipts unless `return_picking_type_id` is cleared (28).
- On an outgoing line `lot_name` is ignored; set `lot_id` (28).
- When bundling warehouse settings in one class, a moved test may depend on the other setting's default (29).
- `result_package_id` is only set by `_check_entire_pack()` when a whole package is reserved (30).
- `_update_available_quantity()` returns `(qty, in_date)`, not a quant (31).
- `inventory_quantity_auto_apply` needs the `inventory_mode` context, not only `inventory_report_mode` (31).
- `action_apply_inventory()` returns `None` without conflict; the conflict wizard needs `Form.from_action` as manager (31).
- Two chained moves: confirm them together before `_validate_move()` on the first (31).
- After deleting a probe file, check `git status`; after a line-range `Read`, check the real line count (25, 29).
- `_get_gather_domain()`'s `lot_id` domain always includes untracked stock (`lot_id=False`) as a
  candidate, even under `strict=True` — isolate a lot-tracked quant with `.filtered('lot_id')` (36).
- `write()`'s forbidden-fields check doesn't cover `quantity`; only `create()`'s own inventory-mode
  branch blocks setting `quantity` and `inventory_quantity` together (36).
- `_apply_inventory()` creates a move even for a diff of exactly 0, unless under a
  `from_inverse_qty` context (36).
- `stock.package`/`stock.quant` already grant `stock.group_stock_user` create/read/write (`cru`, no
  `unlink`) via `ir.access.csv` — don't default to `with_user(self.user_stock_manager)` for them (36, 37).
- A picking joining a batch takes the batch's `user_id`, cleared when the batch has none (37).
- Auto wave moves a delivery's moves to split pickings at confirm: read `move_ids` before confirming (37).
- A receipt set to 0 and `picked` in a validated batch stays `assigned` and leaves the batch, its move goes back to `confirmed` (37).
- `_get_available_quantity`/`_update_available_quantity` both do `self = self.sudo()` as their first
  line - no access boundary to test on them via a restricted user (37).
- `_get_gather_domain()`'s non-strict branch uses `location_id 'child_of' location_id.id` - a parent
  location's available quantity aggregates its sublocations by default; `strict=True` isolates the
  exact location (37).
- `_update_available_quantity` leaves a quant at `0`/`0` when it reaches zero, it doesn't delete it -
  cleanup is a separate, deferred batch operation (`_unlink_zero_quants()`) (37).
- `_update_reserved_quantity()` always returns `None` (its docstring claims `:return: available_quantity`
  but the body has no `return`), its `strict` kwarg is accepted but never passed through, and it only
  ever locks/updates one quant at a time - never distributes across several matching ones (38).
- Reserving beyond what's available isn't blocked - it just pushes one quant further negative; the
  default clamp-to-zero on `_get_available_quantity()` can hide this (aggregate reads unchanged while
  the real number, visible via `allow_negative=True`, keeps getting worse) (38).
- Reserving against a location with zero quants creates a brand new one out of thin air, at
  `quantity=0` with `reserved_quantity` already set, rather than refusing or doing nothing (38).
- `stock.quant.relocate`'s `dest_package_id` (and `stock.quant`'s own `package_id`) are gated
  `groups="stock.group_tracking_lot"` in their views - a `Form` without that group can't read or set
  them at all (`'dest_package_id' was not found in the view`); use `common.py`'s `_enable_packages()` (39).
- A direct field write on an existing product (`self.product.categ_id = ...`,
  `.property_stock_inventory = ...`), not just `.create()`, still needs
  `with_user(self.user_stock_manager)` - `product.group_product_manager` gates product writes either way (39).
- `move_quants(package_dest_id=False, unpack=False)` (the relocate wizard's own call) automatically
  preserves the quant's existing package when no destination package is given - `False` means "keep
  it", not "clear it" (39).
- `product.template.categ_id` has no model-level default (no `required=True`, no default function) -
  `common.py`'s `self.product` fixture is created without one, so `self.product.categ_id` is just
  `False`. Writing a category-level field (`removal_strategy_id`, `packaging_reserve_method`, ...) onto
  an empty `categ_id` is a silent no-op, not an error - always create and assign a dedicated
  `product.category` first rather than mutating `self.product.categ_id` in place or reaching for a
  demo/data-only category like `product.product_category_goods` (40).
