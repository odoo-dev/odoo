---
id: triage-multicompany
title: Triage archive/test_multicompany.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: 9 Multi-company
size: 31 tests / 927 lines
touches: tests/test_*.py (by topic)
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_multicompany.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_multicompany.md` in the reports folder.

## Notes
- No `test_multicompany.py` in the new layout: each test goes to its topic file, in a `<Topic>MultiCompany` class (decision `multi-company-tests-by-topic`).
- Grant `company_ids` to `cls._test_user`, never `cls.env.user` (history 24).

## Where I stopped
(not started)
