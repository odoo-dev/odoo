---
id: triage-product
title: Triage archive/test_product.py
kind: triage
status: open
owner:
since:
updated: 2026-12-02
bucket: none: per test
size: 20 tests / 589 lines
touches: tests/test_*.py (by topic)
blocked-by:
when:
---
## Goal
Triage every test of `archive/test_product.py`: drop / fold into an existing new test / port, one cluster at a time with the task owner (SKILL.md plan step 2), then delete the archived file(s). Triage log: `test_product.md` in the reports folder.

## Notes
- No bucket of its own: each test folds into the topic it concerns.
- Pure view-ACL smoke tests get dropped (decision `drop-view-acl-smoke-tests`).

## Where I stopped
(not started)
