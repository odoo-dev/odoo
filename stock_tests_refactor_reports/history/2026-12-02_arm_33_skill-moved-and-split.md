---
who: arm, lase
when: 2026-12-02
scope: skill moved into the reports folder (symlinked), then split into SKILL.md (method) + STATE.md (state)
tags: skill, symlink, split, STATE.md
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 3300-3319; "User" = arm
---

- User, separately: "move my refactor skill in stock_tests_refactor_reports
  folder and make a syslink" - this file moved from
  `~/.claude/skills/odoo-test-refactor/SKILL.md` to
  `stock_tests_refactor_reports/odoo-test-refactor/SKILL.md` (inside the
  actual git worktree, so it's now part of the shared branch other
  collaborators see), with a symlink left at the original
  `~/.claude/skills/odoo-test-refactor` path so Claude Code's skill
  discovery still finds it. If this file looks stale or missing from the
  old path in a future session, check the symlink first before assuming
  it was deleted.

- Skill split (2026-12-02): this file was carved out of `SKILL.md`, which
  had grown to ~3,500 lines mixing the method with this log. `SKILL.md` now
  keeps only the module-agnostic method (Step 0, plan, process rules, where
  things live, audience rule) and resolves every path at runtime instead of
  hardcoding a checkout; everything above moved here verbatim, apart from
  path placeholders and the triage-convention/audience-rule paragraphs,
  which moved to `SKILL.md`. Progress goes here from now on (see `SKILL.md`
  point 9).

