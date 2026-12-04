---
who: arm
when: 2026-12-04
scope: triage-quant follow-up - owner caught dropped assertions in the GS1 barcode tests
tags: gs1_barcode, get_aggregate_barcodes, test_inventory_adjustment, triage-quant
source: this session
---

Owner asked why `test_quant_gs1_barcode_and_aggregate_batching` no longer
asserted the exact aggregate-barcode strings. No good reason - a real
regression, caught by the owner, not by any audit on my side.

The archived `test_quant_gs1_barcode` and `test_quant_aggregate_barcode`
both asserted the full concatenated `get_aggregate_barcodes()` output
(separator joins, ordering, the batch-split boundary when the length
limit forces two batches, and a literal trailing `\t`), not just the
batch count and a length-under-limit check. My ported versions
(`test_quant_gs1_barcode_and_aggregate_batching` and
`test_gs1_barcode_falls_back_for_non_gs1_compliant_barcodes`) kept the
per-quant barcode assertions but silently dropped the aggregate-string
assertions down to `len(aggregate_barcodes)` plus a length check - weaker
coverage, and directly contradicting `test_quant.md`'s own stated
rationale for this cluster ("kept close to the original assertions -
exact strings are the point"). The second ported test had dropped the
aggregate-barcode check entirely.

Restored both tests' exact-string assertions verbatim from the archive
(same literal strings - the barcodes/lot names/serial names are
unchanged from the archive, so the expected strings didn't need
recomputing). Verified on a real DB: `0 failed, 0 error(s) of 2 tests`.
Updated `test_comparison_review.html`'s `col-new` code for both rows to
match; `test_quant.md`'s existing note needed no change since it was
already (and is now actually) correct.

Lesson: when a triage log claims "kept close to the original assertions",
that claim needs to be true of the actual committed code, not just the
intent at the time - worth a second look whenever porting a test that
asserts exact formatted output, since it's easy to simplify a "check the
shape" verification was never the point.
