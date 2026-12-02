---
who: arm
when: 2026-11 (undated)
scope: snapshot of common.py fixtures/helpers and the deliberately-not-added list (public API now lives in stock_tests.md)
tags: common.py, fixtures, helpers, gather_relevant, create_pick_ship, _update_inventory, not added
source: migrated verbatim from the pre-2026-12-02 STATE.md, lines 419-489; "User" = arm
---


## `common.py`, current shape

*(keep this in sync with the actual file — don't trust it blindly, grep first; this
duplicates `stock_tests.md`'s own helper-API section somewhat, since that's the
public copy — update both together)*

`TestStockCommon(BaseCommon)` — not `ProductCommon`/`ProductVariantsCommon` (both
pull in more than stock tests need; see "Current state" above for the history of
getting here).

`_test_independent_company_xmlid = 'base.test_company'` (puts the class under the
pre-made test company, matching `warehouse` below).

Fixtures (`setUpClass`): `user_stock_manager` (`stock.group_stock_manager,
product.group_product_manager, base.group_system` - the last two added so
tests can reach for `with_user(self.user_stock_manager)` instead of `sudo()`
for product-master-data/technical-settings writes too, see "Current state"),
`user_stock_user` (regular `stock.group_stock_user`, not manager), `warehouse`
(`env.ref('stock.test_warehouse')` — pre-made test data for `base.test_company`,
one-step reception/ship-only delivery are just `stock.warehouse`'s own field
defaults, not set explicitly), `picking_type_in`/`_int`/`_out`, `stock_location`,
`supplier_location`, `customer_location` (referenced, not created - see
"Current state"), `scrap_location` (`cls.env.company.scrap_location_id` -
computed per company, no fixed xmlid/`quick_ref` risk, see "Current state"
11th cluster), `uom_unit`, `uom_pack_6` (created, unlike `uom_unit` - see
"Current state"), `product`/`product_lot`/`product_serial` (storable, each via
`_create_product` - no `categ_id` for now, per User).

Helpers: `_create_product` (classmethod, `with_user(cls.user_stock_manager)` -
no more `sudo()` anywhere in this file, see "Current state"), `_check_inventory`
(assert available quantity per location, auto `allow_negative` for a negative
expectation, optional `lot`), `_create_move` (also defaults `picking_type_id`
- in/out/int inferred from the locations, see "Current state" for why this
matters beyond realism), `_validate_move` (standalone-move lifecycle, no
picking - still sets `picked` conditionally, see "Current state" - confirmed
with User this is correct, not avoidable), `_in_move`/`_out_move` (aliases
combining `_create_move` + `_validate_move` for the given direction, `_in_move`
takes `lot_names`, both take `validate=False` to return the move unvalidated),
`_create_picking`, `_validate_picking` (confirm → assign → `button_validate()`,
resolving any backorder wizard - no direct `picked` writes), `_receipt`/
`_deliver` (aliases combining `_create_picking` + `_validate_picking` for the
given picking type, both take `validate=False` to return the picking freshly
created instead - added once the immediate-validate cluster needed manual
control between creating and validating a receipt/delivery, mirroring
`_in_move`/`_out_move`'s existing flag), `_create_scrap`/`_scrap` (aliases
combining a raw `is_scrap=True` move `.create()` + `_action_scrap()`,
mirroring `_create_move`/`_validate_move` - added for the scrap cluster,
see "Current state" 11th cluster), `_process_backorder_wizard`, `_create_warehouse`
(`with_user(self.user_stock_manager)`, see process point 7 — still needed
here, this one really does create a fresh warehouse), `_create_location` (a sub-location under
`self.stock_location` by default), `_create_orderpoint`.

**Not added (deliberately)**: `gather_relevant`, `create_pick_ship`/
`create_pick_pack_ship` (test_move2.py's MTO-chain factory, narrow/specific — belongs
with whichever file inherits those tests, not the global base), named products
beyond `product`/`product_lot`/`product_serial` (`productA..E` etc.), a dedicated
quant-seeding wrapper (`_update_inventory` was added then dropped again - User's
call, `stock.quant._update_available_quantity(...)` is already a one-liner, call
it directly; no caller needed anything the raw ORM method didn't already give) —
add any of
these once plan step 2 produces a real caller, not before.

`test_move.py` (renamed from `test_move_reservation.py` once its scope
outgrew "reservation" specifically - see "Current state") now has 2
classes: `TestMoveReservation` (`stock.move`/`stock.move.line`-level
mechanics, no picking) and `TestMoveReservationMultiStep` (real 2-step
`pick_ship` warehouse routing, see "Current state" 6th cluster above -
the only class so far that reconfigures `cls.warehouse.delivery_steps`).
Class names themselves weren't renamed, only the file.

