---
who: arm
when: 2026-11 (undated)
scope: archive/test_move.py cluster 24: multicompany orderpoint (group H), then moved to test_warehouse_routing.py and test_multicompany.py deleted
tags: multi-company, orderpoint, company_ids, _test_user, TestWarehouseRoutingMultiCompany, test_multicompany.py
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2004-2093; "User" = arm
---

- 24th cluster: **multicompany orderpoint** (group H:
  `test_multicompany_orderpoint_horizon_and_deadline` - 1 test, the last
  archived test in `test_move.py`). Originally flagged to defer (real
  replenishment/multicompany scope, no existing cluster touches it, and
  it would open an entirely unexplored `test_multicompany.py` bucket).
  Asked User whether to tackle it now or truly leave it deferred - User's
  answer redirected the placement entirely: "Put it in transferflow in a
  new class for multi company. Don't create a new company but use ones
  from test data in base." New class, `TestTransferFlowMultiCompany(TestStockCommon)`,
  appended to `test_transfer_flow.py` (not `test_multicompany.py` at all).
  Used `base.test_company_template2` (one of several pre-made,
  non-branch, independent test companies `base` ships specifically for
  this purpose - found by reading `odoo/addons/base/tests/data/res_company.xml`)
  instead of `res.company.create()`.
  Getting a restricted `stock.group_stock_user` test user to legitimately
  operate across two companies took real investigation, all via
  throwaway probes (added temporarily to `tests/__init__.py`, removed
  after each):
  1. `env.companies`/`env.company` validate `context['allowed_company_ids']`
     against `self.user._get_company_ids()` (`res_users.py` ~822-825, a
     fresh DB search on `res.company.user_ids`, not a cached field) - so
     granting the second company requires an actual `company_ids` write
     on the user record, not just rebinding the env's context.
  2. `stock.move.create()`'s own code in a bare non-nested call keeps an
     explicit `with_context(allowed_company_ids=...)` override correctly
     - confirmed this specific mechanism works in isolation before
     building the real class around it.
  3. The real blocker, found by tracing `BaseCommon._callSetUp()`
     (`base/tests/common.py` ~89-104): `self.env` is only rebound to
     `self._test_user` **per test method**, inside `_callSetUp()` - during
     `setUpClass` itself, `cls.env.user` is still the admin/superuser test
     account (`_test_user_groups` only creates `cls._test_user`, it
     doesn't rebind `cls.env` to it). My first attempt granted `company_b`
     to `cls.env.user` inside `setUpClass`, which silently granted it to
     the wrong record - the actual restricted user the test method later
     runs as (`cls._test_user`) never got it, reproducing the exact same
     `AccessError: Access to unauthorized or invalid companies` from
     inside the test method despite the grant appearing to have "worked"
     moments earlier. Fixed by targeting `cls._test_user` explicitly (not
     `cls.env.user`) in `setUpClass`. **Lesson for any future
     multi-company test in this refactor**: grant `company_ids` to
     `cls._test_user` specifically, never `cls.env.user`, when doing it
     from `setUpClass`.
  New test,
  `test_orderpoint_replenishment_deadline_and_horizon_follow_its_own_company`:
  one orderpoint (company fixed to `base.test_company`, the class's own
  company - never changed) is replenished once "as" `company_b` (horizon
  30) and once "as" `self.env.company` (horizon 365, the default) via
  `with_company()` - both times, the resulting receipt's deadline and the
  replenishment info's displayed horizon days follow the orderpoint's own
  fixed company, never the company that was merely "active" when
  triggering the replenishment. This is a genuine multi-company isolation
  guard, not a tautology - if the bug this guards against existed, acting
  "as" `company_b` would leak its horizon (30) into the displayed text
  instead of the orderpoint's own (365), and the assertion would catch
  it. 1 archived → 1 new test, kept close to the original's structure and
  intent, just placed per User's explicit routing rather than in a new
  bucket file. `test_transfer_flow.py` now 422 lines, 16 tests across 2
  classes (`TestTransferFlow` 15 + `TestTransferFlowMultiCompany`'s 1).
  Real DB run: `TestTransferFlowMultiCompany` 1/1 passing, 0 errors.

  **This closes out `test_move.py`'s triage** - every one of its 170
  original tests has now been decided (kept/ported, dropped, merged, or
  explicitly left open/deferred per earlier clusters' own notes: `test_out_3`,
  `test_past_quantity`, `test_past_availability_in_strict_mode`,
  `test_product_tree_views`, `test_newly_added_move_line_is_picked_if_move_is_picked`,
  `test_move_line_compute_locations` - these 6 remain genuinely
  undecided, not overlooked).

- Follow-up, after `test_move.py`'s triage closed out: User: "Can you
  move the last company test in test_warehouse_routing and delete
  test_multicompany file." Moved `TestTransferFlowMultiCompany` (cluster
  24's new class, see above) out of `test_transfer_flow.py` entirely,
  into `test_warehouse_routing.py` as `TestWarehouseRoutingMultiCompany`
  - placed right after the (still otherwise-empty) `TestWarehouseRouting`
  class, since that class's own docstring already specifically calls out
  "replenishment (reordering rules, the replenish wizard)" as its
  territory, a better thematic fit than picking-level `test_transfer_flow.py`
  for an orderpoint/replenishment test. Moved the `Command`/`json.loads`
  imports along with it (now unused in `test_transfer_flow.py`, added to
  `test_warehouse_routing.py` instead). Deleted the empty
  `test_multicompany.py` scaffold outright (it never gained any content -
  this was its only candidate test, now rehomed) and dropped its import
  from `tests/__init__.py`. `test_transfer_flow.py` now 381 lines/15
  tests (1 class); `test_warehouse_routing.py` now 396 lines/14 tests
  across 2 classes (`TestWarehouseRoutingMultiCompany`'s 1 +
  `TestPutaway`'s 13 - `TestWarehouseRouting` itself stays empty, no
  tests of its own yet). Real DB run: the four affected classes together
  29/29 passing, 0 errors.

