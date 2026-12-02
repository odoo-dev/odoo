---
id: repoint-cross-addon-imports
title: Repoint other addons' imports of archived stock test classes
kind: cleanup
status: open
owner:
since:
updated: 2026-12-02
bucket:
size: ~6 addons
touches: addons/{stock_delivery,mrp,product_expiry,sale_stock,sale_mrp,purchase_stock}/tests
blocked-by:
when: final layout frozen (SKILL.md point 4)
---
## Goal
Fix every other addon that imports a moved/archived stock test base class (`TestPackingCommon`, `TestReportsCommon`, `StockGenerateCommon`, ...) in one pass.

## Where I stopped
(not started)
