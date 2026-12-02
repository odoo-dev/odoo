---
who: arm
when: 2026-11 (undated)
scope: archive/test_inventory.py + archive/test_quant_inventory_mode.py triaged together into TestInventoryAdjustment
tags: inventory, inventory_mode, inventory_quantity_auto_apply, conflict wizard, _update_available_quantity, action_apply_inventory, action_revert
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 3205-3252; "User" = arm
---

- **"We can do the next ones" → triaged `archive/test_inventory.py` +
  `archive/test_quant_inventory_mode.py` together** (29 tests, 2 files),
  since the original coverage pass had already flagged them as "two eras
  of the same feature" and there was already an empty scaffold
  (`test_inventory_adjustment.py`) purpose-built for exactly this. Full
  triage/rationale in `test_inventory.md`. Net: 20 new tests in
  `TestInventoryAdjustment`, 1 more (`test_revert_scrap_move` →
  `test_reverting_a_scrap_restores_the_quantity`) moved into `test_scrap.py`
  instead - `action_revert()` is a shared mechanism, but exercised via a
  scrap move, not an inventory one, so it belongs in the scrap-focused file.
  Dropped 4 as redundant (one zero-diff-apply test that didn't assert
  anything new; one access-rights test that was really just re-testing
  the project-wide "restricted user has no stock access" fact, not
  anything inventory-specific). Verified: full `/stock` tag **196/196
  passing, 0 errors** (up from 175).

  Several real, non-obvious bugs surfaced only by running against a real
  DB (worth remembering for any future quant/inventory-adjustment test):
  - `stock.quant._update_available_quantity()` returns
    `(available_quantity, in_date)` - a float and a datetime, **not** a
    quant recordset. Fetch the actual quant separately
    (`_gather(..., strict=True)`) if the test needs the record.
  - `inventory_quantity_auto_apply`'s inverse (`_set_inventory_quantity`)
    only fires when `_is_inventory_mode()` is true, which checks the
    `inventory_mode` context key specifically - `inventory_report_mode`
    alone (even though that's the context key the *archived* test used
    for its own `with_context()` call) isn't enough; stack both contexts.
  - `action_apply_inventory()` returns the conflict-wizard action dict
    only when something's outdated; otherwise it falls through to an
    implicit `None`, never `True` - don't assert `is True` on a "no
    conflict" apply, just check falsiness.
  - Writing `group_ids` on any user (even a test-only one like
    `user_stock_manager`) needs `.sudo()` - the acting test user
    otherwise lacks `res.users` write access, the same generic
    restriction already everywhere else in this suite.
  - A chain of two `stock.move`s needs
    `(move_a + move_b)._action_confirm()` called together *before*
    validating the first one with `common.py`'s `_validate_move()` -
    that helper only confirms the move it's given, not its whole
    downstream chain, so the second move is left in `'draft'` forever
    otherwise.
  - `stock.inventory.conflict`'s own wizard needs
    `stock.group_stock_manager` access to even open - build its `Form`
    via `Form.from_action(self.env(user=self.user_stock_manager), action)`
    (same pattern `common.py`'s own `_process_backorder_wizard()` already
    uses for the backorder wizard), not by constructing the `Form`
    straight from the model under the test class's own default
    restricted user.
