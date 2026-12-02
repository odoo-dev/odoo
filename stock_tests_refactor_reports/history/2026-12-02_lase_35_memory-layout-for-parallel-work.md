---
who: lase
when: 2026-12-02
scope: skill memory reorganised for parallel work: STATE.md split into STATE.md + tasks/ + decisions/ + history/, board.sh added
tags: skill, memory, tasks, board.sh, claim, handoff, decisions, history, recall, parallel, STATE.md
---

- Problem: `STATE.md` had grown to 3,328 lines / 224 KB, read whole at every session start; its
  "Current state" said "last updated 2026-11-03" while the real state sat at the bottom of a
  2,750-line log; open items were scattered through the log (~38 "re-add once" / "revisit" /
  "follow-up" mentions) while "Open questions" held 2. And the refactor is meant to be shared:
  several people on different tasks at once, so any single file everyone appends to
  (STATE.md, a TODO.md, an index) would conflict on every push.
- Layout now (rule: one file per piece of work, shared files only if rarely changed or regenerable):
  - `STATE.md` rewritten as a ~120-line snapshot: layout, bucket -> task map, what common.py
    deliberately lacks, verified gotchas. The helper API is no longer duplicated here, it lives in
    `stock_tests.md` only.
  - `tasks/` 26 tasks (16 triage, 4 cleanup, 1 question, 5 ideas), all `open`, no owner. Claim =
    front-matter edit committed alone and pushed at once; "Where I stopped" is the handoff.
  - `decisions/` 14 module-specific decisions pulled out of the log (Decision / Why / How to apply).
  - `history/` the old STATE.md split by cluster into 34 files, verbatim (a script checked that the
    34 bodies put back together equal the old file exactly), each with a `scope`/`tags` header to grep.
  - `odoo-test-refactor/board.sh` prints MINE / OTHERS AT WORK / FREE / DEFERRED / IDEAS, flags
    in-progress tasks not updated for 7 days, and warns when two active tasks touch the same file.
- SKILL.md: Step 0 now resolves `ME` (git handle) and runs the board; new sections "Working in
  parallel" (claim, while working, ending a session, stale claims) and "Recall" (decisions ->
  history headers -> triage logs -> `git log -S` -> tasks); point 9 rewritten (rule / decision /
  progress / what happened / gotcha, each in its own place); point 17 delegates the history entry
  too and says to regenerate the aggregate reports on conflict.
- Not claimed for anyone: only arm has worked on the refactor so far.
- Open, not done here: the unpushed skill-split commit `ac61b8c7aaf4` and this change both still have
  to reach the shared branch before anyone else can use the board.
