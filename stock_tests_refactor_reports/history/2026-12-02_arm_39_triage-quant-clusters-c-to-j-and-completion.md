---
who: arm
when: 2026-12-02
scope: task triage-quant, clusters C-J (42 tests) of archive/test_quant.py, plus the bug-fixing round that followed - task done, file deleted
tags: strict gather, lot_id, package_id, _gather, removal strategy, FIFO, LIFO, closest location, least packages, A*, packaging_reserve_method, GS1 barcode, relocate wizard, stock.group_tracking_lot, _enable_packages, action_done cache, in-date, consignment, triage-quant done
source: this session
---

Finished `triage-quant` in one solo pass over the remaining 42 tests (owner:
"do all the cluster I will review all at once" - decision
`solo-full-file-triage`), then fixed everything the real-DB run caught.
Full per-test detail: `test_quant.md`.

## The pass itself

Read the rest of the archived file (lines 329-1921), re-derived the actual
clustering from content rather than the original approximate guess (cluster
C was 8 tests, not 7 - two "in-date" tests turned out to be removal-strategy
tests using `in_date` as the FIFO/LIFO tiebreaker). Wrote 41 new tests
across five new sections in `test_inventory_adjustment.py` ("Quant CRUD &
constraints", "Quant merging & history", "In-date & consignment tracking",
"GS1 barcode", "Relocate wizard"), additions to `test_move.py`'s existing
removal-strategy/UoM-conversion sections plus a new "Caching during
`_action_done`" section (with two new private helpers,
`_set_least_packages_strategy`/`_generate_packaged_stock`, scoped to
`TestStockMove` since nothing else needs them), and one test moved to
`test_lot_serial.py`. One archived test dropped outright
(`test_action_done_1`, a smoke-test mashup already far better covered by
clusters A/B); one archived 100+ line test (`test_relocate`) split into 4
focused tests instead of ported as a monolith, per the "one lesson per
test"/clean-rewrite convention.

A real finding worth its own line: `move_quants()` (the mechanism behind
both the relocate wizard and inventory adjustments) only ever updates ONE
quant per call (`_update_available_quantity`'s own `try_lock_for_update(limit=1)`),
same single-quant-at-a-time behavior already found for `_update_reserved_quantity`
in cluster B (history 38) - consistent, not a coincidence, it's the same
underlying primitive.

## The bug-fixing round

First full-suite run after writing all 41 tests: **9 failed, 1 error** (out
of a focused `TestStockMove`+`TestInventoryAdjustment`-only run that had
looked clean - turned out that run's own `--test-tags
/stock:TestStockMove,TestInventoryAdjustment` was wrong: a bare class name
after the first comma has no `/stock:` prefix, so only `TestStockMove`
actually ran; `TestInventoryAdjustment`'s new tests were never exercised at
all. Lesson: multiple classes need their own `/module:` prefix each,
comma-joining bare names after the first doesn't work.).

Of the real failures, **8 of them traced to the exact same single mistake**:
a `_gather(product, location, strict=True)` call, re-reading a quant right
after an operation that changed its `lot_id` or `package_id`, without
passing that same field to the call. `_get_gather_domain()`'s strict branch
requires an exact match on `lot_id`/`package_id`/`owner_id` too, not just
product+location - omitting one silently narrows the domain to "that field
= False" and returns the wrong (often empty) quant. This produced wildly
different-looking symptoms that all turned out to be the same root cause:
`False != 'Test /Stock - sn1'` (display name), `0 != 1` (quant count),
`stock.lot(46,) != stock.lot()` (a return's lot), `stock.package() !=
stock.package(6,)` (relocated package), `AssertionError: False is not true`
(`is_partial_package`, because the wizard's `quant_ids` context came from an
accidentally-empty quant recordset for the same reason). STATE.md already
had a gotcha about this for `lot_id` specifically (history 13) - clearly
not prominent enough to prevent recurring 8 times in one session, so: (a)
generalized that gotcha to cover `package_id`/`owner_id` too, (b) promoted
it to SKILL.md point 24 as its own rule with the exact failure signatures
listed, so a future session recognizes the pattern immediately instead of
treating each one as a fresh mystery.

Two more distinct bugs, found empirically (never assumed): `self.product.categ_id
= ...`/`.property_stock_inventory = ...` (direct field writes, not
`.create()`) still need `with_user(self.user_stock_manager)` -
`product.group_product_manager` gates product writes either way, a
first-draft omission. And the relocate-wizard tests needed
`stock.group_tracking_lot` granted before a `Form` could even read
`dest_package_id` (`'dest_package_id' was not found in the view`) - added
`common.py`'s `_enable_packages()`, mirroring `_enable_lot()`'s existing
shape, since multiple tests needed it (SKILL.md point 5's demand-driven
bar).

Second full run: down to 5 failures, all in the relocate-wizard tests,
all variants of the SAME `_gather(strict=True)` bug (missing `package_id=`
this time, not `lot_id=`) - fixed the same way. Third full run: **257/257,
0 errors.**

## One archived test missed entirely on the first pass

Before closing the task, diffed every `def test_` name in the archived
file against every archived test name mentioned anywhere in `test_quant.md`
- not just trusting the cluster-by-cluster read-through was exhaustive.
Found `test_change_tracking_1` (toggling a product from consumable to
storable *after* a move's quantity is already set retroactively creates
the matching reserved quant) had no disposition at all - neither kept,
merged, nor dropped, just silently absent from every cluster list. Ported
as `test_making_a_product_storable_retroactively_reserves_an_already_set_move`
in `test_move.py`'s "Availability / reservation (cont'd)" section,
verified in isolation then with a fourth full run: **258/258, 0 errors.**
General lesson: a clustering pass based on reading through the file
top-to-bottom can still drop one - a final name-for-name audit against
the archive before closing out a file is cheap insurance.

## Wrap-up

`archive/test_quant.py` deleted (`git rm`). STATE.md's "Archived files
fully triaged" list, bucket table, and gotchas updated; `triage-quant` task
marked `done`.
