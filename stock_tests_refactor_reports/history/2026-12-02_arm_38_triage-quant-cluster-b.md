---
who: arm
when: 2026-12-02
scope: task triage-quant, cluster B (reserved quantity mechanics) of archive/test_quant.py
tags: _update_reserved_quantity, _update_available_quantity, reserved_quantity, strict, allow_negative, phantom quant, test_inventory_adjustment
source: this session
---

Continued `triage-quant` with cluster B (6 archived tests, `increase/decrease_reserved_quantity_*`).
Full detail, test-by-test: `test_quant.md`.

Two of the six archived tests (`increase_4`, `increase_5`) share a broken
assertion that went unnoticed until read against the real method: both do
`self.assertFalse(reserved_quants)` on `_update_reserved_quantity()`'s return
value - but that method's docstring claims `:return: available_quantity`
while its body has no `return` statement at all, so the call always
evaluates to `None` and the assertion is trivially true regardless of what
actually happened. Verified by probing what each test's own scenario
*actually* does on a real DB before rewriting:

- `increase_4` (two already-reserved quants, net available 0, reserve 10
  more): nothing blocks it - one quant's `reserved_quantity` goes from 7 to
  17 (further over-reserved), while `_get_available_quantity()`'s default
  clamp-to-zero makes the aggregate read unchanged (`0.0`); the real number
  (`-10.0`) only shows with `allow_negative=True`. The clamp can hide a
  quant getting *worse*, not just staying the same.
- `increase_5` (reserve against a location with zero quants): creates a
  brand new quant out of thin air, at `quantity=0`,
  `reserved_quantity=<requested>` - confirmed via probe:
  `[(0.0, 1.0)]`.

Both rewritten around these real, previously-unasserted lessons instead of
the broken assertion.

Also found while reading `_update_available_quantity`'s own implementation
(the common underlying call): it locks and updates exactly one quant per
call (`try_lock_for_update(limit=1)`), never distributing a reservation
across several matching ones, even though two archived tests' docstrings
("two quants... together", "multiple quants... together") imply something
more distributed. The *aggregate* available-quantity assertion still comes
out right either way (it's a plain sum across quants), so the archived
tests weren't wrong, just not checking the actually-interesting part.
`increase_2` rewritten to assert the per-quant state directly (confirmed via
probe: `[(5.0, 10.0), (5.0, 0.0)]` - one quant takes the full hit, the other
stays untouched); `increase_3` dropped as the same lesson with bigger
numbers and no new angle.

Also noted: `_update_reserved_quantity()` accepts a `strict` kwarg
(`decrease_reserved_quantity_1` passes `strict=True` explicitly) but never
passes it through to `_update_available_quantity()` - dead parameter, not
worth preserving in the new test.

Net: 6 archived -> 4 new tests, all added to `test_inventory_adjustment.py`'s
"Quant availability mechanics" section, right after cluster A. Full `/stock`
tag verified: 215/215, 0 errors (up from 211).

Remaining on `triage-quant`: clusters C-J (42 tests) - in-date/consignment
tracking, tracking/lot/serial quant behavior, CRUD/creation basics,
relocate/adjust via quant, package merging/unpacking, removal strategy (all
of `TestStockQuantRemovalStrategy`), caching, misc singles.
