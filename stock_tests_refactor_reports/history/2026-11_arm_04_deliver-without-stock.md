---
who: arm
when: 2026-11 (undated)
scope: new test with no archived origin: forcing a delivery without stock
tags: test_deliver_without_stock, negative quant, overpicking
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 569-584; "User" = arm
---

- User asked directly ("do we have a test that forces an extra quantity for a
  delivery?", then "add a test that forces a delivery without any stock") -
  answered the first from memory/grep (yes: `test_overpicking_unreserves_other_move`
  validates `quantity=30` against a 15-demand move), then added
  `test_deliver_without_stock` for the second - a genuinely new test with no
  archived origin, placed under the basic receipt/delivery cluster (right
  after `test_deliver_non_storable`, per User's placement instruction).
  Forcing a delivery with zero stock creates a negative quant at the source
  location, same as a receipt does at the supplier. Since this test has no
  archived-test origin, it doesn't fit `test_move.md`'s normal
  archived→new mapping format - added a row there anyway (marked "none —
  new") rather than leaving it untracked, and updated every count this
  touched across `00_MASTER_SUMMARY.md` and `dashboard.html` (23 tests now,
  426 lines, ~2,092 queries) - the archived-test disposition counts (23
  kept/4 dropped/4 open/139 untouched) are unaffected, only the *new* test
  total changed. 23/23 passing, verified via real DB.
