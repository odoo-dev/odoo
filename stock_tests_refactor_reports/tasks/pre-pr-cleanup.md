---
id: pre-pr-cleanup
title: Remove the reports folder and the skill from the branch, squash
kind: cleanup
status: open
owner:
since:
updated: 2026-12-02
bucket:
size: small
touches: stock_tests_refactor_reports/
blocked-by: repoint-cross-addon-imports
when: right before the PR
---
## Goal
The reports folder (this one, including `odoo-test-refactor/`) never ships. Move it out of the branch, squash the scratch commits (e.g. `ac61b8c7aaf4`), keep `stock_tests.md`.

## Where I stopped
(not started)
