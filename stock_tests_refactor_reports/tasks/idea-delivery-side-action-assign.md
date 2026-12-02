---
id: idea-delivery-side-action-assign
title: Maybe drop explicit _action_assign() after confirm on deliveries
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
Confirm already reserves when the picking type keeps `reservation_method = at_confirm`. Only receipts were cleaned up; delivery-side calls were left alone "unless asked" (history 01).

## Where I stopped
(not started)
