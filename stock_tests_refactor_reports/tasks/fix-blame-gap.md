---
id: fix-blame-gap
title: Split the big refactor commit so archive/test_move.py keeps its blame
kind: cleanup
status: open
owner:
since:
updated: 2026-12-02
bucket:
size: history rewrite
touches: git history
blocked-by:
when: before the PR, everyone agrees on a force-push
---
## Goal
`archive/test_move.py` shows as a NEW file in `1707c57db7a8` because the new `test_move.py` reuses the path, so plain `git blame` loses the old history. Fix: one pure `git mv` commit, then the rewrite commit.

## Notes
- Rewrites shared history: only when nobody has unpushed work, announced to all.

## Where I stopped
(not started)
