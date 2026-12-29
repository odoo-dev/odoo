---
id: tour-tests-get-their-own-httpcase-class
date: 2026-12-04
by: arm
status: superseded
superseded-by: tours-vs-hoot
source: this session, task triage-immediate-and-picking-tours
---

## Decision
A browser tour test (`HttpCase`, `self.start_tour(...)`) ported from an
archived file gets placed into whichever topical bucket file its own feature
belongs to (same model-level placement rule as any other test, SKILL.md point
23) - but inside a **new, dedicated class** in that file,
`@tagged('-at_install', 'post_install') class Test<File>Tour(HttpCase)`, never
mixed into that file's existing `TestStockCommon`-based class(es).

## Why
A tour test needs a real running page (a browser) to do anything at all - it
is not just "a `TransactionCase` test that happens to call one extra
method". Folding it into an existing `TestStockCommon`-based class would
blur what that class actually needs to run (`TestStockCommon`'s own fixtures
- `self.product`, `self.user_stock_manager`, `_create_move`, ... - don't
apply to an `HttpCase`, which talks to a real HTTP server instead of a bare
transaction). This is the first tour test ported in this refactor
(`archive/test_picking_tours.py`, task `triage-immediate-and-picking-tours`)
- no earlier precedent existed to follow, so this is this session's own call,
not an instruction from the owner.

## How to apply
When porting a tour test:
1. Decide its real topical home by model/feature, same as any other test -
   don't default to wherever the task's `touches:` field originally guessed.
2. If that file doesn't have a `Test<File>Tour(HttpCase)` class yet, add one,
   tagged `@tagged('-at_install', 'post_install')` (matching the archive's own
   tagging - `HttpCase` tours are post-install by nature, they need the full
   module graph installed and running).
3. This sandbox has no browser (chrome/chromium) - a tour test's own
   `start_tour()` call self-skips here rather than erroring
   (`odoo/tests/common.py`'s own "chrome headless tests will be skipped"
   path). Verification in this sandbox is therefore limited to confirming the
   test's own Python setup runs cleanly up to that skip point - the actual
   browser-driven assertions are exercised elsewhere (CI/a machine with a
   real browser), not here.

`triage-report-tours-overview` (bucket 8, open) will need this same choice
for its own tour tests - this decision already answers it.
