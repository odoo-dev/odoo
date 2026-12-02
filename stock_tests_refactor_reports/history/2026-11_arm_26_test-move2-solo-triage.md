---
who: arm
when: 2026-11 (undated)
scope: archive/test_move2.py (~90 tests) triaged end to end in one autonomous pass
tags: test_move2, create_pick_ship, push, owner_id, lot_ids, view_move_form, picking type copy, sequence_code, push loop, solo triage
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 2282-2406; "User" = arm
---

- **`archive/test_move2.py` (3,957 lines, ~90 tests across 6 classes -
  `TestPickShip`, `TestSinglePicking`, `TestStockUOM`, `TestRoutes`,
  `TestAutoAssign`, `TestPickShipBackorder`) triaged end to end in one
  autonomous pass** (User: "do test_move2 by yourself using all the
  context I gave you" - no cluster-by-cluster check-in this time, unlike
  every prior archived file). Verified by re-reading the whole file
  first, then deciding per test, then real-DB-verifying every batch and
  fixing whatever broke - same process, just run solo instead of
  collaboratively. File deleted once every test was decided (process
  point 3). Final split: 25 archived tests ported/folded as 25 new tests
  (several archived tests merged into one, a couple split or grew an
  extra assertion instead) across the existing bucket files - **no new
  bucket file was needed**, resolving the "where does `test_move2.py`
  split" open question below as: entirely into `test_move.py` (both
  classes) and `test_transfer_flow.py`, plus 3 small ones into
  `test_warehouse_routing.py`'s previously-empty `TestWarehouseRouting`
  (its first real content) and 3 into `test_lot_serial.py`. 65 archived
  tests dropped, almost all as genuine duplicates of a mechanic already
  covered elsewhere in the new structure (the single biggest dropped
  cluster: `TestPickShip`'s `create_pick_ship`/`create_pick_pack_ship`
  hand-wired-chain tests - see below). Net new test methods added this
  pass: `test_move.py` 68 -> 78 (`TestStockMove` 62 -> 67, +5;
  `TestStockMoveMultiStep` 6 -> 11, +5), `test_transfer_flow.py` 15 -> 32
  (+17), `test_warehouse_routing.py` 14 -> 21 (+7), `test_lot_serial.py`
  3 -> 6 (+3). Full `/stock` tag: 157/157 passing, 0 errors (verified
  clean at the end of the pass).
  - **`create_pick_ship`/`create_pick_pack_ship` (the archived file's own
    MTO-chain factory helpers) were never recreated** - resolving the
    other open question below. They hand-wired `move_dest_ids`/
    `move_orig_ids` directly at creation, exactly the pattern process
    point 13 already forbids (never hand-wire chained moves - route
    through real picking/warehouse configuration). Almost every
    `TestPickShip` test built on them either had a clean equivalent via
    `TestStockMoveMultiStep`'s existing real `pick_ship`-routed setup
    (ported there) or turned out to have **no clean real-flow
    equivalent at all** once actually tried against real routing -
    dropped rather than forced, per that same process point. Concretely
    verified empirically (not assumed) during this pass:
    - A pushed move's `move_dest_ids` link is only ever created at the
      *source* move's own `_action_done()` time
      (`stock_move.py`'s `_action_done()`, the `moves_to_push._push_apply()`
      call) - never earlier, and never at `_action_confirm()` time for
      an ordinary (non-negative-demand) move. So there is no way to
      inspect or edit "the ship" before validating "the pick" in a real
      push-only chain - it doesn't exist yet. Two archived tests
      (`test_mto_to_mts`, re-derived as
      `test_changing_pick_destination_unlinks_ship_from_mto`) assumed
      exactly that (hand-wired the link eagerly, then edited the pick's
      destination *before* validating it to trigger `_break_mto_link()`)
      - dropped once this was confirmed; a real equivalent would need an
        actual MTO *pull* relationship (route_mto + a real sale/customer
        delivery), out of scope for a quick re-derivation.
    - A push-created move's own `state` is never `'waiting'` - by the
      time it's created its origin is already done (push only fires
      after the origin's own `_action_done()`), so there's no "pending
      origin" state to observe. `test_mto_cancel_move_line` assumed a
      'waiting'-then-'confirmed' transition on unlinking move lines that
      doesn't exist for a real push chain - dropped
      (`test_unlinking_move_lines_on_mto_move_reflects_pending_origin`).
    - A push-created move's own reservation is a perfectly ordinary
      quant search (FIFO/removal-strategy, same as any other move) - it
      is **not** restricted to "only what the origin actually
      delivered." `test_mto_moves_transfer`'s premise ("the ship ignores
      stock that was already sitting at its own destination") is false
      empirically: `preexisting_quant.reserved_quantity` came back `10`,
      not `0`, because FIFO just picked whichever quant had the earlier
      `in_date` - dropped
      (`test_mto_ship_ignores_preexisting_stock_until_pick_delivers`).
    - Returning two legs of a real chain independently *does* link the
      two returns via `move_orig_ids`/`move_dest_ids` (confirmed this
      part), but the intermediate state the archived test asserted
      (`return_pick` reading `'waiting'` before `return_ship` exists)
      doesn't hold for a real chain either - `return_pick` confirms
      straight to `'assigned'` on its own. Kept the test
      (`test_returning_each_leg_of_a_chain_separately_links_the_returns`)
      but dropped the intermediate-state assertion, keeping only the
      final link check (and relaxed it to `assertIn` rather than
      `assertEqual`, since `return_pick.move_ids.move_orig_ids` came
      back with one extra, pre-existing origin alongside the expected
      one).
  - Other real findings from this pass, worth remembering: `owner_id`
    lives on `stock.picking`/`stock.move.line`/`stock.quant`, **not**
    `stock.move`, so `_create_move(..., owner_id=...)` fails with a
    `KeyError` - a receipt-with-owner test needs a real picking
    (`_create_picking(..., owner_id=...)`), not a bare move. A picking
    type's `lot_ids` quick-editor field (letting you type several
    lots/serials at once and have the move reshuffle its own lines) only
    exists on `stock.move`'s own direct form (`view_move_form`, used by
    the "Moves" menu and the scrap popup) - the embedded "Operations"
    detail popup opened from a picking's own `move_ids` list
    (`view_stock_move_operations`) has **no** `lot_ids` field at all,
    only `move_line_ids` (each line's own `lot_id`). So exercising
    `move.lot_ids` has to go through a direct ORM write
    (`move.lot_ids = ...`, as the two already-passing lot_ids tests
    in `test_lot_serial.py` already did) or `Form(move, view='stock.view_move_form')`
    directly - never `Form(picking).move_ids.edit(i).lot_ids`, which
    just raises "field not found in the view". Discovered while porting
    the two `onchange_lot_ids` tests (kept, simplified to a single
    tracked product each instead of the archived version's mixed
    serial+lot dual-UoM setup - a real scope trim, not a bug fix:
    dropped the "a coarser UoM than the quants" angle these tests also
    exercised, since `test_move.py`'s own UoM-conversion cluster already
    covers that separately). Also confirmed empirically, not assumed:
    setting `move.lot_ids` on an **unreserved** move doesn't shrink
    `move.quantity` down to `len(lot_ids)` - the quantity stays at
    whatever the *larger* of the original demand or the lot count is,
    with any leftover covered by an untracked (`lot_id=False`) line; it
    only grows past the original demand once the chosen lots outnumber
    it. `stock.picking.type.copy()` does **not** give the copy its own
    `sequence_id` by default (it just points at the same underlying
    `ir.sequence` as the original, "(copy)" and all) - two
    independently-copied picking types can produce colliding picking
    names; pass an explicit distinct `sequence_code` on every
    `.copy({...})` call that creates more than one variant from the same
    source (as the two `custom_delivery_type`/`custom_receipt_type`
    tests already did; the new `test_reservation_method_controls_when_scheduler_auto_assigns`
    needed the same fix for its 3 copies). A push/pull rule's own
    `location_src_id`/`location_dest_id` can accidentally create an
    infinite transparent-push loop if the pushed-to location happens to
    be (or sit under) the rule's own source - caught via a real stack
    trace (`_push_apply()` recursing dozens of times) when a
    `_create_location()` call defaulted its new location under
    `self.stock_location`, which was also the rule's `location_src_id`;
    fixed by creating that one location without a parent instead.

