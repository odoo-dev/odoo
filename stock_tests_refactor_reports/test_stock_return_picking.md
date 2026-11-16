# `archive/test_stock_return_picking.py` — triage log

Test-by-test record of what was decided for `archive/test_stock_return_picking.py`
(359 lines, 8 test methods, single class `TestReturnPicking`).

Triaged **solo, end to end, in one pass**, like `test_move2.py` — User: "do
another archived file... I will check the reporting to review it." No
per-cluster check-in; every decision below is this session's own call,
verified against a real DB afterward. The file is now deleted (process
point 3 — archived files go once every test is decided).

All 8 tests were already squarely "Returns" territory — no new bucket/file
needed. Everything landed in the existing `test_transfer_flow.py`
(`TestTransferFlow`'s own "Returns" section, or `TestTransferFlowMultiStep`
for the one that needs a real pick → ship chain).

Legend: **kept** (ported, usually renamed/simplified) · **merged** (folded
into another kept test) · **dropped** (not ported).

| Original name | Status | New name | Why |
|---|---|---|---|
| `test_stock_return_picking_line_creation` | **merged** | into `test_return_preserves_each_moves_own_uom` | Same lesson as `test_return_picking_with_different_uom` below, from the other angle (two moves, different UoMs, same product, in one picking) — one combined test covers both: a return line per move, each still in its own UoM. |
| `test_return_picking_SN_pack` | **merged** | its one non-trivial assertion folded into `test_return_to_a_different_location_than_the_original_source` | The serial/pack-in-a-box setup wasn't actually asserted on (no package-specific check) — only genuinely new bit was "a return never copies the original picking's own assigned `user_id`", added as one extra assertion to an existing return test instead of a whole new one. |
| `test_return_location` | **dropped** | — | Redundant: the "unqualified return defaults to the original source location" premise is already implicit in `test_return_to_a_different_location_than_the_original_source`'s own first (`return_to_source`) branch, which never overrides `location_dest_id` and still ends up back at the original source. |
| `test_return_incoming_picking` | **kept (renamed, refocused)** | `test_return_of_a_receipt_carries_over_its_owner` | The archive literally tested `partner_id` ("Contact") carryover, but that's not actually the consignment feature - `owner_id` ("Assign Owner") is. Rewritten around `owner_id` instead, per User correction; kept the `reference` assertions (unrelated to partner/owner) as-is. |
| `test_stock_return_for_exchange` | **kept (split)** | `test_exchange_creates_a_linked_replacement_receipt` | The archive bundled lifecycle/structure checks (return/exchange picking types, serial pre-selection, backorder-of-a-return) with quantity/forecast checks into one long test — split by concern. This half: the exchange picking is a real new receipt, explicitly unlinked from the original move chain (`move_orig_ids`/`origin_returned_move_id` both cleared). `action_exchange()` had zero coverage anywhere in the new suite before this. |
| `test_product_quantities_in_return_for_exchange` | **kept (split)** | `test_exchange_restores_the_returned_quantity_once_received` | Other half of the same feature: on-hand quantity drops when the return ships, but the forecast never does (the exchange is already expected) — on-hand catches back up once the exchange itself is received. |
| `test_return_picking_with_different_uom` | **merged** | into `test_return_preserves_each_moves_own_uom` | A return line keeps the exact UoM of the move it's returning (even non-default) rather than reverting to the product's own default UoM — same underlying lesson as `test_stock_return_picking_line_creation` above, kept as one test instead of two. |
| `test_return_pick_after_returning_partial_delivery` | **dropped** | — | Initially ported (renamed) into `TestTransferFlowMultiStep` as `test_returning_the_picks_own_remainder_sources_from_output`, verified passing - then deleted on User's later call ("not interesting"). |

## Totals

Of the 8 archived tests: **4 kept as their own new test method** (2 of
which are splits of the same original test, counted once each: the
exchange pair), **1 kept but folded entirely into an existing test as one
extra assertion**, **2 merged together into a single new test**
(`test_stock_return_picking_line_creation` + `test_return_picking_with_different_uom`
→ `test_return_preserves_each_moves_own_uom`), **2 dropped** (1 as
redundant, 1 as not interesting enough to keep after the fact).
0 left open.

Net change to the suite: **4 new test methods** from this file, **1
existing test extended** by one assertion
(`test_return_to_a_different_location_than_the_original_source`).
Separately, prompted by a direct User question after this file's own
triage was done (not derived from this archive), one more new test was
added to `TestTransferFlow`: `test_returning_part_of_a_delivered_package_leaves_it_with_the_customer`.

Verified: all new/changed tests pass in isolation; full `/stock` tag
**175/175 passing, 0 errors** (net unchanged from the post-triage 175,
after +2 new tests and -1 dropped since: see SKILL.md for the detailed
timeline).
