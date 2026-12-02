---
id: idea-mto-cancel-move-line
title: Maybe port test_mto_cancel_move_line (state recompute from origins)
kind: idea
status: open
owner:
since:
updated: 2026-12-02
bucket: 2
size:
touches: tests/test_move.py
blocked-by:
when:
---
## Goal
`test_mto_cancel_move_line` (archive/test_move2.py) reproduces under the all-pull chain but was not ported: its lesson is a `_recompute_state()` nuance (state follows `move_orig_ids` completion/backorder). Left as a candidate for a separate pass (history 27).

## Where I stopped
(not started)
