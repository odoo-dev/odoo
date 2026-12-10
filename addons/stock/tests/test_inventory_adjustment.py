# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, HttpCase, tagged

from odoo.addons.stock.tests.common import TestStockCommon


class TestInventoryAdjustment(TestStockCommon):
    """ Inventory adjustments and quant mechanics: counts (apply/revert), direct
    quant CRUD, and relocating stock.
    """

    _test_user_groups = ('stock.group_stock_user',)

    # ---- Quant availability mechanics ----

    def test_get_available_quantity_with_no_quants_is_zero(self):
        """ No quants at all for a product/location - available quantity is
        0. """
        self.assertEqual(self.env['stock.quant']._get_available_quantity(self.product, self.stock_location), 0)

    def test_get_available_quantity_with_a_single_quant(self):
        """ A single quant's own `quantity` is the available quantity. """
        self.env['stock.quant'].create({
            'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 1,
        })
        self.assertEqual(self.env['stock.quant']._get_available_quantity(self.product, self.stock_location), 1)

    def test_get_available_quantity_sums_across_multiple_quants(self):
        """ Available quantity sums `quantity` across every quant sharing
        the same product/location. """
        for _i in range(3):
            self.env['stock.quant'].create({
                'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 1,
            })
        self.assertEqual(self.env['stock.quant']._get_available_quantity(self.product, self.stock_location), 3)

    def test_get_available_quantity_clamps_a_net_negative_to_zero(self):
        """ Quants summing to a negative net (e.g. more negative stock than
        positive) read as 0 by default - the default never reports a
        negative available quantity. """
        Quant = self.env['stock.quant']
        for _i in range(3):
            Quant.create({'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 1})
        Quant.create({'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': -3})
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)

    def test_get_available_quantity_subtracts_reserved_per_quant(self):
        """ Available quantity subtracts each quant's own `reserved_quantity`
        before summing, not just the total reserved across all of them. """
        Quant = self.env['stock.quant']
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 10, 'reserved_quantity': 9,
        })
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 1, 'reserved_quantity': 1,
        })
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 1)

    def test_get_available_quantity_allow_negative_shows_the_real_deficit(self):
        """ Over-reserving beyond what's actually there clamps the available
        quantity to 0 by default - `allow_negative=True` reveals how far
        negative it actually went. """
        Quant = self.env['stock.quant']
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 10, 'reserved_quantity': 20,
        })
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 5, 'reserved_quantity': 0,
        })
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)
        self.assertEqual(
            Quant._get_available_quantity(self.product, self.stock_location, allow_negative=True), -5)

    def test_get_available_quantity_for_a_lot_filters_by_lot(self):
        """ For a tracked product, `_get_available_quantity` with a `lot_id`
        takes a different code path (per-lot, not a plain sum) - over-
        reserving a specific lot's quant clamps that lot's own available
        quantity to 0 by default, same as the untracked case, with
        `allow_negative=True` showing how far negative it actually went. """
        lot = self.env['stock.lot'].create({'name': 'lot1', 'product_id': self.product_lot.id})
        self.env['stock.quant'].create({
            'product_id': self.product_lot.id,
            'location_id': self.stock_location.id,
            'quantity': 10,
            'reserved_quantity': 20,
            'lot_id': lot.id,
        })
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.product_lot, self.stock_location, lot_id=lot), 0)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.product_lot, self.stock_location, lot_id=lot, allow_negative=True),
            -10)

    def test_non_storable_products_have_no_available_quantity(self):
        """ A non-storable (consumable) product never has quants - available
        quantity is always 0, and trying to create one directly through
        `_update_available_quantity` raises instead of silently doing
        nothing. """
        consumable = self._create_product(name='Consumable', is_storable=False)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(consumable, self.stock_location), 0)
        with self.assertRaises(ValidationError):
            self.env['stock.quant']._update_available_quantity(consumable, self.stock_location, 1)

    def test_update_available_quantity_creates_a_quant_from_scratch(self):
        """ `_update_available_quantity` creates a quant from nothing when
        none exists yet for the product/location - a positive delta leaves
        it at that quantity, a negative one leaves it negative (visible only
        with `allow_negative=True`, clamped to 0 otherwise). """
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.product, self.stock_location, 1)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 1)

        Quant._update_available_quantity(self.product_lot, self.stock_location, -1)
        self.assertEqual(Quant._get_available_quantity(self.product_lot, self.stock_location), 0)
        self.assertEqual(
            Quant._get_available_quantity(self.product_lot, self.stock_location, allow_negative=True), -1)

    def test_update_available_quantity_reuses_an_existing_quant(self):
        """ `_update_available_quantity` updates an existing quant in place
        rather than creating a new row alongside it, in both directions. """
        Quant = self.env['stock.quant']
        Quant.create({'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 2})
        Quant._update_available_quantity(self.product, self.stock_location, 1)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 3)
        self.assertEqual(len(Quant._gather(self.product, self.stock_location, strict=True)), 1)

        Quant._update_available_quantity(self.product, self.stock_location, -1)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 2)
        self.assertEqual(len(Quant._gather(self.product, self.stock_location, strict=True)), 1)

    def test_get_available_quantity_aggregates_sublocations_unless_strict(self):
        """ By default (non-strict), the available quantity at a location
        includes stock sitting in its sublocations too - `strict=True`
        restricts it to that exact location only. """
        child_loc = self._create_location('Child')
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.product, self.stock_location, 1)
        Quant._update_available_quantity(self.product, child_loc, 1)

        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 2)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location, strict=True), 1)
        self.assertEqual(Quant._get_available_quantity(self.product, child_loc), 1)

    def test_quants_and_view_locations_are_incompatible(self):
        """ A 'view' location can never hold a quant, in either direction:
        trying to add stock to one raises, and converting a location that
        already has stock to 'view' raises too. """
        view_location = self._create_location('View', usage='view')
        with self.assertRaises(ValidationError):
            self.env['stock.quant']._update_available_quantity(self.product, view_location, 1)

        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        with self.assertRaises(UserError):
            self.stock_location.with_user(self.user_stock_manager).usage = 'view'

    def test_update_available_quantity_quant_survives_reaching_zero(self):
        """ Decreasing a quant's quantity down to exactly 0 leaves the quant
        row in place (at 0/0) rather than deleting it - cleanup of fully-
        zeroed quants is a separate, deferred batch operation
        (`_unlink_zero_quants()`), not something `_update_available_quantity`
        does inline. """
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.product, self.stock_location, 5)
        Quant._update_available_quantity(self.product, self.stock_location, -5)

        quant = Quant._gather(self.product, self.stock_location, strict=True)
        self.assertEqual(len(quant), 1)
        self.assertEqual(quant.quantity, 0)
        self.assertEqual(quant.reserved_quantity, 0)

    def test_update_reserved_quantity_on_a_single_quant(self):
        """ `_update_reserved_quantity` reserves (or frees) quantity on a
        single quant, in both directions. """
        Quant = self.env['stock.quant']
        Quant.create({'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 10})
        Quant._update_reserved_quantity(self.product, self.stock_location, 10)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)

        Quant._update_reserved_quantity(self.product, self.stock_location, -10)
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 10)

    def test_update_reserved_quantity_only_touches_one_quant_at_a_time(self):
        """ `_update_reserved_quantity` never distributes a reservation
        across several matching quants - it locks and updates exactly one
        of them, even when the requested quantity is more than that single
        quant holds. The available-quantity aggregate still comes out
        right (it's a plain sum across quants), but only one quant's own
        `reserved_quantity` actually changes. """
        Quant = self.env['stock.quant']
        for _i in range(2):
            Quant.create({'product_id': self.product.id, 'location_id': self.stock_location.id, 'quantity': 5})
        Quant._update_reserved_quantity(self.product, self.stock_location, 10)

        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)
        quants = Quant._gather(self.product, self.stock_location, strict=True)
        self.assertEqual(sorted(quants.mapped('reserved_quantity')), [0, 10])

    def test_update_reserved_quantity_is_not_blocked_by_a_lack_of_availability(self):
        """ Nothing stops `_update_reserved_quantity` from reserving more
        than is actually there - it just pushes whichever quant it touches
        further into negative territory. The default clamp-to-zero on
        `_get_available_quantity` can hide this: the aggregate reads
        unchanged (0) even though the real number went further negative,
        visible only with `allow_negative=True`. """
        Quant = self.env['stock.quant']
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 5, 'reserved_quantity': 7,
        })
        Quant.create({
            'product_id': self.product.id, 'location_id': self.stock_location.id,
            'quantity': 12, 'reserved_quantity': 10,
        })
        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)

        Quant._update_reserved_quantity(self.product, self.stock_location, 10)

        self.assertEqual(Quant._get_available_quantity(self.product, self.stock_location), 0)
        self.assertEqual(
            Quant._get_available_quantity(self.product, self.stock_location, allow_negative=True), -10)

    def test_update_reserved_quantity_creates_a_phantom_quant_from_nothing(self):
        """ Reserving against a location with no quant at all creates one
        out of thin air - at `quantity=0`, already `reserved_quantity`-set,
        rather than refusing or doing nothing. """
        Quant = self.env['stock.quant']
        self.assertFalse(Quant._gather(self.product, self.stock_location, strict=True))

        Quant._update_reserved_quantity(self.product, self.stock_location, 1)

        quant = Quant._gather(self.product, self.stock_location, strict=True)
        self.assertEqual(len(quant), 1)
        self.assertEqual(quant.quantity, 0)
        self.assertEqual(quant.reserved_quantity, 1)

    # ---- Applying an adjustment ----

    def test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location(self):
        """ Counting a quant that doesn't exist yet, once applied, already
        creates a move from the product's own Inventory Loss location into
        the counted one - counting more on top of that creates another,
        separate move the same way; counting less than what's on hand
        creates one the other way around instead. Until applied, a count
        is just a staged `inventory_quantity`, the real `quantity` doesn't
        move at all. """
        quant = self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 12,
        })
        self.assertEqual(quant.quantity, 0)
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 12)
        move_create = self.env['stock.move'].search([('product_id', '=', self.product.id)])
        self.assertEqual(len(move_create), 1)
        self.assertEqual(move_create.location_id, self.product.property_stock_inventory)
        self.assertEqual(move_create.location_dest_id, self.stock_location)

        quant.inventory_quantity = 24
        self.assertEqual(quant.quantity, 12)
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 24)
        move_increase = self.env['stock.move'].search([('product_id', '=', self.product.id)]) - move_create
        self.assertEqual(len(move_increase), 1)
        self.assertEqual(move_increase.location_id, self.product.property_stock_inventory)
        self.assertEqual(move_increase.location_dest_id, self.stock_location)

        quant.inventory_quantity = 10
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 10)
        move_decrease = self.env['stock.move'].search([('product_id', '=', self.product.id)]) - move_create - move_increase
        self.assertEqual(len(move_decrease), 1)
        self.assertEqual(move_decrease.location_id, self.stock_location)
        self.assertEqual(move_decrease.location_dest_id, self.product.property_stock_inventory)

        # In inventory mode, a user can't set `quantity` directly - only
        # `inventory_quantity` (staged until applied) - so creating a
        # quant with both set together raises.
        with self.assertRaises(UserError):
            self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
                'product_id': self.product.id,
                'location_id': self.stock_location.id,
                'quantity': 5,
                'inventory_quantity': 8,
            })

    def test_counting_the_same_quantity_still_leaves_a_zero_quantity_move_as_a_record(self):
        """ Counting a quant to exactly what it already is doesn't change
        the quantity at all, but still creates a 0-quantity move line - a
        record that a count happened, not skipped silently just because
        nothing changed. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'quantity': 10,
        })
        quant.inventory_quantity = 10
        quant.action_apply_inventory()

        self.assertEqual(quant.quantity, 10)
        move_line = self.env['stock.move.line'].search([
            ('product_id', '=', self.product.id), ('is_inventory', '=', True),
        ])
        self.assertEqual(len(move_line), 1)
        self.assertEqual(move_line.quantity, 0)
        self.assertEqual(move_line.move_id.state, 'done')

    def test_writing_inventory_quantity_on_an_existing_quant_updates_it_in_place(self):
        """ Creating a quant with `inventory_quantity` for a (product,
        location) that already has a quant updates that same quant in
        place, in inventory mode - it doesn't create a second one. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 12)
        existing = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)

        same_quant = self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 24,
        })
        same_quant.action_apply_inventory()

        self.assertEqual(same_quant.id, existing.id)
        self.assertEqual(existing.quantity, 24)

    def test_inventory_report_mode_auto_applies_on_write(self):
        """ `inventory_quantity_auto_apply` (the inventory report's own
        quick-count column) applies immediately on write - no separate
        `action_apply_inventory()` call needed - and each successive count
        still produces its own move line. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 100,
        })
        quant.action_apply_inventory()
        self.assertEqual(self.product.qty_available, 100)

        quant.with_context(inventory_mode=True, inventory_report_mode=True).inventory_quantity_auto_apply = 75
        self.assertEqual(self.product.qty_available, 75)

        move_lines = self.env['stock.move.line'].search([('product_id', '=', self.product.id)])
        self.assertRecordValues(move_lines, [{'quantity': 100}, {'quantity': 25}])

    def test_inventory_adjustment_reason_becomes_the_moves_reference(self):
        """ The reason entered on the "apply" wizard becomes the resulting
        `stock.move`'s own reference, not left generic. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 1,
        })
        wizard_form = Form(self.env['stock.inventory.adjustment.name'].with_context(default_quant_ids=quant.ids))
        wizard_form.inventory_adjustment_name = 'Inventory Adjustment - Test'
        wizard_form.save().action_apply()

        self.assertTrue(self.env['stock.move'].search([('reference', '=', 'Inventory Adjustment - Test')]))

    def test_zeroing_out_inventory_falls_back_to_the_default_loss_location_when_unset(self):
        """ Zeroing out a quant's on-hand quantity through the report still
        works when the product has no `property_stock_inventory` override -
        it falls back to the model-level default loss location. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 10,
        })
        self.product.with_user(self.user_stock_manager).property_stock_inventory = False

        quant.with_context(inventory_report_mode=True).action_set_inventory_quantity_zero()

        loss_location_id = self.env['ir.default']._get_model_defaults('product.template').get('property_stock_inventory')
        move_line = self.env['stock.move.line'].search([('product_id', '=', self.product.id)])
        self.assertEqual(move_line.location_dest_id.id, loss_location_id)
        self.assertEqual(quant.inventory_quantity, 0)

    # ---- Tracking ----

    def test_assigning_an_owner_through_an_inventory_adjustment(self):
        """ Counting stock on behalf of an explicit owner through an
        inventory adjustment lands it on the resulting quant, same as a
        receipt would. """
        owner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Owner'})
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 5,
            'owner_id': owner.id,
        })

        quant.action_apply_inventory()

        self._check_inventory(self.product, {self.stock_location: 5}, owner=owner)

    def test_inventory_quantity_over_one_for_a_single_serial_raises(self):
        """ A serial number represents exactly one unit - counting 2 units
        under the same serial in one location raises. """
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        quant = self.env['stock.quant'].create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': serial.id,
            'inventory_quantity': 2,
        })

        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()

    def test_adding_an_untracked_quant_alongside_a_tracked_products_lots(self):
        """ Even for a serial-tracked product, an inventory adjustment can
        still add a quant with no lot at all - counted separately from the
        serial-tracked ones, not merged into them. """
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        self.env['stock.quant'].create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': serial.id,
            'inventory_quantity': 1,
        }).action_apply_inventory()

        self.env['stock.quant'].create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()

        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.product_serial.id), ('location_id', '=', self.stock_location.id),
        ])
        self.assertEqual(len(quants), 2)
        self._check_inventory(self.product_serial, {self.stock_location: 11})

        Quant = self.env['stock.quant']
        # Non-strict: the lot is just a hint, every quant for the product at
        # the location still counts, lot-tracked or not.
        self.assertEqual(Quant._get_available_quantity(self.product_serial, self.stock_location, lot_id=serial, strict=False), 11.0)
        # Strict with no lot_id specified only matches the untracked quant
        # (lot_id is part of the match key, so it means "lot_id = False" here).
        self.assertEqual(Quant._get_available_quantity(self.product_serial, self.stock_location, strict=True), 10.0)
        # Default (non-strict, no lot_id): everything, same as above.
        self.assertEqual(Quant._get_available_quantity(self.product_serial, self.stock_location), 11.0)
        self.assertEqual(len(Quant._gather(self.product_serial, self.stock_location, lot_id=serial, strict=True).filtered('lot_id')), 1)
        self.assertEqual(len(Quant._gather(self.product_serial, self.stock_location, strict=True)), 1)
        self.assertEqual(len(Quant._gather(self.product_serial, self.stock_location)), 2)

    def test_reserving_against_a_specific_lot_does_not_touch_the_untracked_quant(self):
        """ Reserving strictly against one lot of a serial-tracked product
        only affects that lot's own quant - an untracked quant for the same
        product/location keeps its own quantity fully available. """
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.product_serial, self.stock_location, 1)
        Quant._update_available_quantity(self.product_serial, self.stock_location, 1, lot_id=serial)

        Quant._update_reserved_quantity(self.product_serial, self.stock_location, 1, lot_id=serial, strict=True)

        self.assertEqual(Quant._get_available_quantity(self.product_serial, self.stock_location), 1)
        self.assertEqual(
            Quant._get_available_quantity(self.product_serial, self.stock_location, lot_id=serial, strict=True), 0)

    def test_reusing_a_serial_number_elsewhere_only_warns(self):
        """ Re-using a serial number that's already counted somewhere else
        isn't blocked (unlike counting 2 units under one serial in the same
        spot) - it's just flagged with a warning on the UI's onchange. """
        other_location = self._create_location('Other')
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        self.env['stock.quant'].create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': serial.id,
            'inventory_quantity': 1,
        }).action_apply_inventory()

        dupe = self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': other_location.id,
            'lot_id': serial.id,
            'inventory_quantity': 1,
        })
        dupe.action_apply_inventory()

        warning = dupe._onchange_serial_number()
        message = warning.get('warning', {}).get('message', '')
        self.assertIn(f'The Serial Number ({serial.name}) is already used in location(s)', message)
        self.assertIn(self.stock_location.display_name, message)

    # ---- Duplicates & conflicts ----

    def test_duplicate_quants_merge_into_one_on_quant_tasks(self):
        """ Two quants for the exact same (product, location, owner) - one
        already applied, one still a staged count - are a data glitch, not
        two real stock positions: the periodic `_quant_tasks()` merges them
        back into a single quant, keeping the staged count. """
        owner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Owner'})
        vals = {
            'product_id': self.product.id,
            'owner_id': owner.id,
            'location_id': self.stock_location.id,
            'quantity': 1,
        }
        self.env['stock.quant'].create(vals)
        self.env['stock.quant'].create(dict(vals, inventory_quantity=1))
        self.assertEqual(len(self.env['stock.quant']._gather(self.product, self.stock_location, owner_id=owner)), 2)

        self.env['stock.quant']._quant_tasks()

        quants = self.env['stock.quant']._gather(self.product, self.stock_location, owner_id=owner)
        self.assertEqual(len(quants), 1)
        self.assertEqual(quants.quantity, 2)
        self.assertEqual(quants.inventory_quantity, 1)

    def test_outdated_inventory_count_opens_a_conflict_wizard(self):
        """ Counting a quant, then moving stock out of it before applying
        the count, makes the count outdated - applying it then opens a
        conflict wizard instead of silently overwriting; keeping the
        counted quantity re-applies it as the new diff on top of what
        actually happened since. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 7)
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.stock_location.id),
        ])
        quant.inventory_quantity = 5
        self.assertEqual(quant.inventory_diff_quantity, -2)

        self._deliver(moves=[(self.product, 3)])
        self.assertEqual(quant.inventory_diff_quantity, -2)
        self.assertEqual(quant.quantity, 4)

        conflict_action = quant.action_apply_inventory()
        conflict_wizard = Form.from_action(self.env(user=self.user_stock_manager), conflict_action).save()
        conflict_wizard.quant_to_fix_ids.inventory_quantity = 5
        conflict_wizard.action_keep_counted_quantity()

        self.assertEqual(quant.inventory_diff_quantity, 0)
        self.assertEqual(quant.quantity, 5)

    def test_outdated_inventory_count_opens_a_conflict_wizard_keep_difference(self):
        """ Faced with the same conflict, keeping the difference instead
        reapplies the original shortfall (the gap between what was
        counted and what was expected at the time) on top of whatever
        the quant actually is now, rather than reasserting the absolute
        counted number. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 7)
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.stock_location.id),
        ])
        quant.inventory_quantity = 5
        self.assertEqual(quant.inventory_diff_quantity, -2)

        self._deliver(moves=[(self.product, 3)])
        self.assertEqual(quant.inventory_diff_quantity, -2)
        self.assertEqual(quant.quantity, 4)

        conflict_action = quant.action_apply_inventory()
        conflict_wizard = Form.from_action(self.env(user=self.user_stock_manager), conflict_action).save()
        conflict_wizard.action_keep_difference()

        self.assertEqual(quant.inventory_diff_quantity, 0)
        self.assertEqual(quant.quantity, 2)

    def test_outdated_inventory_count_auto_corrects_on_rewrite(self):
        """ Instead of going through the conflict wizard, simply re-setting
        the (already outdated) `inventory_quantity` live-recomputes it
        against whatever the quant actually is now. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'quantity': 7,
            'inventory_quantity': 7,
        })
        quant.invalidate_recordset()

        self._deliver(moves=[(self.product, 4)])
        self.assertEqual(quant.inventory_quantity, 7)
        self.assertEqual(quant.inventory_diff_quantity, 0)

        quant.inventory_quantity = 3
        self.assertEqual(quant.inventory_diff_quantity, 0)

    def test_inventory_count_conflict_is_scoped_to_its_own_product(self):
        """ Applying a count isn't blocked or flagged just because some
        other, unrelated product's quant was touched in the meantime. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'quantity': 7,
            'inventory_quantity': 5,
        })
        self.env['stock.quant']._update_available_quantity(self.product_lot, self.stock_location, 22)

        action = quant.action_apply_inventory()

        self.assertFalse(action)
        self.assertEqual(quant.quantity, 5)

    # ---- Counting workflow ----

    def test_requesting_a_count_marks_sibling_quants_in_the_same_location(self):
        """ Requesting a count for one lot-tracked quant also marks every
        other quant of that same product in that same location as to
        count (there's no reason to count one serial and not its
        neighbours) - quants in other locations are left alone. """
        self._enable_lot()
        other_location = self._create_location('Other')
        serials = self.env['stock.lot'].with_user(self.user_stock_manager).create([
            {'name': f'sn{i + 1}', 'product_id': self.product_serial.id} for i in range(3)
        ])
        quants = self.env['stock.quant'].create([
            {'location_id': self.stock_location.id, 'product_id': self.product_serial.id, 'lot_id': serials[0].id, 'inventory_quantity': 1},
            {'location_id': self.stock_location.id, 'product_id': self.product_serial.id, 'lot_id': serials[1].id, 'inventory_quantity': 1},
            {'location_id': other_location.id, 'product_id': self.product_serial.id, 'lot_id': serials[2].id, 'inventory_quantity': 1},
        ])

        request_wizard = self.env['stock.request.count'].with_user(self.user_stock_manager).create({
            'quant_ids': quants[0].ids,
            'show_expected_quantity': False,
            'user_id': self.user_stock_manager.id,
        })
        request_wizard.action_request_count()

        self.assertRecordValues(quants, [
            {'location_id': self.stock_location.id, 'user_id': self.user_stock_manager.id},
            {'location_id': self.stock_location.id, 'user_id': self.user_stock_manager.id},
            {'location_id': other_location.id, 'user_id': False},
        ])

    # ---- Cyclic counts ----

    def test_cyclic_inventory_dates(self):
        """ A location with its own `cyclic_inventory_frequency` gets its
        quants' `inventory_date` auto-set that many days out (or tomorrow,
        if a prior count already makes it overdue); one without any
        cyclic frequency falls back to the company's annual count day
        instead (clamped to the last day of the month in a short month).
        Applying a count then advances the location to its next cycle. """
        today = fields.Date.today()

        cyclic_location = self._create_location('Cyclic', cyclic_inventory_frequency=2)
        overdue_location = self._create_location(
            'Overdue', cyclic_inventory_frequency=2, last_inventory_date=today - timedelta(days=5))
        annual_location = self._create_location('Annual')
        annual_location.company_id.write({
            'annual_inventory_day': str(today.day), 'annual_inventory_month': str(today.month),
        })

        self.assertEqual(cyclic_location.next_inventory_date, today + timedelta(days=2))
        # Already overdue (5 days since the last count, 2-day frequency) -> next is just tomorrow.
        self.assertEqual(overdue_location.next_inventory_date, today + timedelta(days=1))

        self.env['stock.quant']._update_available_quantity(self.product, cyclic_location, 5)
        self.env['stock.quant']._update_available_quantity(self.product, overdue_location, 5)
        self.env['stock.quant']._update_available_quantity(self.product, annual_location, 5)
        cyclic_quant = self.env['stock.quant'].search([('location_id', '=', cyclic_location.id)])
        annual_quant = self.env['stock.quant'].search([('location_id', '=', annual_location.id)])
        self.assertEqual(cyclic_quant.inventory_date, cyclic_location.next_inventory_date)
        # No cyclic frequency of its own -> falls back to the company's annual day, a year out
        # (clamped to the last feasible day of the month, e.g. on a leap day in a non-leap year).
        next_annual_date = min((today + relativedelta(years=1)).day, int(annual_location.company_id.annual_inventory_day))
        self.assertEqual(annual_quant.inventory_date.day, next_annual_date)
        self.assertEqual(annual_quant.inventory_date.month, int(annual_location.company_id.annual_inventory_month))

        cyclic_quant.inventory_quantity = 10
        (cyclic_quant | annual_quant).action_apply_inventory()

        self.assertEqual(cyclic_location.last_inventory_date, fields.Date.today())
        self.assertEqual(cyclic_location.next_inventory_date, today + timedelta(days=2))
        self.assertEqual(cyclic_quant.inventory_date, today + timedelta(days=2))

    # ---- Reverting ----

    def test_reverting_an_inventory_adjustment_undoes_it(self):
        """ `action_revert()` on an adjustment's own move line undoes
        exactly that adjustment. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 0.4,
        })
        quant.action_apply_inventory()
        self.assertEqual(self.product.qty_available, 0.4)

        move_line = self.env['stock.move.line'].search([('product_id', '=', self.product.id), ('is_inventory', '=', True)])
        move_line.action_revert()

        self.assertEqual(self.product.qty_available, 0)

    def test_reverting_multiple_inventory_adjustments_undoes_each(self):
        """ Reverting several inventory move lines at once undoes each of
        them, not just the first/last. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 100,
        })
        quant.action_apply_inventory()
        quant.inventory_quantity = 150
        quant.action_apply_inventory()
        self.assertEqual(self.product.qty_available, 150)

        move_lines = self.env['stock.move.line'].search([('product_id', '=', self.product.id), ('is_inventory', '=', True)])
        self.assertEqual(len(move_lines), 2)
        move_lines.action_revert()

        self.assertEqual(self.product.qty_available, 0)

    def test_setting_inventory_quantity_to_zero_deletes_the_quant(self):
        """ Counting a quant down to zero through the report's quick-count
        column empties it, and the periodic cleanup
        (`_unlink_zero_quants()`) then deletes the now-empty row
        entirely - it doesn't linger at 0. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 100,
        })
        quant.action_apply_inventory()

        quant.with_context(inventory_report_mode=True).action_set_inventory_quantity_zero()
        self.assertEqual(quant.quantity, 0)

        quant.flush_recordset()
        quant._unlink_zero_quants()

        self.assertFalse(quant.exists())

    def test_reverting_a_packaged_quants_adjustment_avoids_negative_quants(self):
        """ Reverting the adjustments that first added, then removed, a
        packaged quant restores it cleanly - no negative quant left
        behind, and the package ends up holding nothing once both
        reverts are applied. """
        package = self.env['stock.package'].create({'name': 'Pack'})
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 1,
            'package_id': package.id,
        })
        quant.action_apply_inventory()
        quant.inventory_quantity = 0
        quant.action_apply_inventory()

        move_lines = self.env['stock.move.line'].search([
            ('product_id', '=', self.product.id), ('is_inventory', '=', True),
        ], order='id asc')
        move_lines[1].action_revert()
        self.assertRecordValues(package.quant_ids, [{'quantity': 1}])

        move_lines[0].action_revert()
        self.assertFalse(package.quant_ids)

    # ---- Quant CRUD & constraints ----

    def test_quants_cannot_be_copied(self):
        """ Duplicating a quant is never allowed - a quant represents a real
        physical count, copying it would create a phantom one. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 10,
        })
        with self.assertRaises(UserError):
            quant.copy()

    def test_lot_of_product_different_from_quant_raises(self):
        """ A quant's `lot_id` must belong to the same product as the
        quant - a stale/mismatched lot is a data-integrity error, not
        something to silently allow. """
        other_lot_product = self._create_product(name='Other Lot Product', tracking='lot')
        other_lot = self.env['stock.lot'].create({'name': 'A', 'product_id': other_lot_product.id})
        with self.assertRaises(ValidationError):
            self.env['stock.quant'].create({
                'product_id': self.product_lot.id,
                'location_id': self.stock_location.id,
                'quantity': 20,
                'lot_id': other_lot.id,
            })

    def test_quant_display_name_includes_the_lot_when_tracked(self):
        """ A quant's display name is just its location, except when
        lot-tracked - then the lot name is appended. """
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(self.product, self.stock_location, 1)
        Quant._update_available_quantity(self.product_serial, self.stock_location, 1, lot_id=serial)

        untracked_quant = Quant._gather(self.product, self.stock_location, strict=True)
        tracked_quant = Quant._gather(self.product_serial, self.stock_location, lot_id=serial, strict=True)
        self.assertEqual(untracked_quant.display_name, self.stock_location.display_name)
        self.assertEqual(tracked_quant.display_name, f'{self.stock_location.display_name} - {serial.name}')

    def test_quant_created_by_a_transfer_is_not_marked_as_an_inventory_count(self):
        """ A quant created or updated by validating an ordinary transfer
        has neither `inventory_quantity_set` nor `inventory_diff_quantity`
        touched - both are inventory-adjustment concepts, specific to
        quants touched through the inventory-count UI, not any quant
        write. """
        self._receipt(moves=[(self.product, 5)])
        quant = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)
        self.assertFalse(quant.inventory_quantity_set)
        self.assertEqual(quant.inventory_diff_quantity, 0)

    def test_quant_access_rights_cru_no_unlink(self):
        """ A user with no stock access at all can't create or write a
        quant (`AccessError`); `stock.group_stock_user` can create/read/
        write (including through inventory mode) but still can't unlink
        one directly - deletion is reserved for the periodic cleanup
        (`_unlink_zero_quants()`), not a user action. """
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'quantity': 1,
        })
        no_access_user = self._create_new_internal_user(name='No Stock Access', login='no_stock_access', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.env['stock.quant'].with_user(no_access_user).create({
                'product_id': self.product.id,
                'location_id': self.stock_location.id,
                'quantity': 1,
            })
        with self.assertRaises(AccessError):
            quant.with_user(no_access_user).write({'quantity': 2})

        quant.with_user(self.user_stock_user).with_context(inventory_mode=True).write({'quantity': 3})
        self.assertEqual(quant.quantity, 3)
        with self.assertRaises(AccessError):
            quant.with_user(self.user_stock_user).unlink()

    # ---- Quant merging & history ----

    def test_unpacking_merges_with_an_existing_on_hand_quant(self):
        """ Unpacking a package whose product already has stock on hand at
        the same location merges into that existing quant rather than
        leaving two separate rows. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        package = self.env['stock.package'].create({'name': 'Super Package'})
        receipt = self._receipt(moves=[(self.product, 10)], validate=False)
        receipt.action_confirm()
        receipt.move_ids.move_line_ids.write({'quantity': 10, 'result_package_id': package.id})
        receipt.move_ids.picked = True
        receipt.button_validate()

        package.unpack()

        quant = self.env['stock.quant'].search([('product_id', '=', self.product.id), ('on_hand', '=', True)])
        self.assertEqual(len(quant), 1)
        # `_merge_quants()` runs a raw SQL UPDATE, invisible to the ORM cache.
        quant.invalidate_recordset(['quantity'])
        self.assertEqual(quant.quantity, 11)

    def test_clean_quant_after_package_move(self):
        """ Delivering an entire package leaves no stale quant behind at the
        source location for that package. """
        package = self.env['stock.package'].create({'name': 'Pack'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1, package_id=package)

        self._deliver(moves=[(self.product, 1)])

        self.assertFalse(self.env['stock.quant'].search_count([
            ('product_id', '=', self.product.id), ('package_id', '=', package.id), ('location_id', '=', self.stock_location.id),
        ]))

    def test_unpacking_preserves_the_quants_move_history(self):
        """ A quant's move-line history survives unpacking its package - it
        stays findable through `action_view_stock_moves()`. """
        package = self.env['stock.package'].create({'name': 'Super Package'})
        receipt = self._receipt(moves=[(self.product, 5)], validate=False)
        receipt.action_confirm()
        receipt.move_ids.move_line_ids.write({'quantity': 5, 'result_package_id': package.id})
        receipt.move_ids.picked = True
        receipt.button_validate()
        package.unpack()

        quant = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)
        action = quant.action_view_stock_moves()
        self.assertTrue(self.env['stock.move.line'].search(action['domain']))

    # ---- In-date tracking ----

    def test_update_available_quantity_returns_the_new_total_and_sets_in_date(self):
        """ `_update_available_quantity()` returns `(new_total, in_date)` -
        the total reflects whatever was already there plus the delta, and
        `in_date` is always set, even for an untracked product. """
        Quant = self.env['stock.quant']
        quantity, in_date = Quant._update_available_quantity(self.product, self.stock_location, 1)
        self.assertEqual(quantity, 1)
        self.assertTrue(in_date)

        quantity, in_date = Quant._update_available_quantity(self.product, self.stock_location, 2)
        self.assertEqual(quantity, 3)
        self.assertTrue(in_date)

    def test_update_available_quantity_sets_in_date_for_a_tracked_quant(self):
        """ The same (new_total, in_date) return shape applies to a tracked
        quant too. """
        serial = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        quantity, in_date = self.env['stock.quant']._update_available_quantity(
            self.product_serial, self.stock_location, 1, lot_id=serial)
        self.assertEqual(quantity, 1)
        self.assertTrue(in_date)

    def test_merging_a_lot_at_different_times_keeps_the_earliest_in_date(self):
        """ Receiving the same lot at the same location at different times
        merges into one quant - the surviving `in_date` is the earliest of
        the two, not the latest. """
        lot = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'lot1', 'product_id': self.product_lot.id,
        })
        Quant = self.env['stock.quant']
        recent = fields.Datetime.now()
        Quant._update_available_quantity(self.product_lot, self.stock_location, 1, lot_id=lot, in_date=recent)

        quant = Quant._gather(self.product_lot, self.stock_location, lot_id=lot, strict=True)
        self.assertEqual(len(quant), 1)
        self.assertEqual(quant.quantity, 1)
        self.assertEqual(quant.in_date, recent)

        earlier = recent - timedelta(days=5)
        Quant._update_available_quantity(self.product_lot, self.stock_location, 1, lot_id=lot, in_date=earlier)

        quant = Quant._gather(self.product_lot, self.stock_location, lot_id=lot, strict=True)
        self.assertEqual(len(quant), 1)
        self.assertEqual(quant.quantity, 2)
        self.assertEqual(quant.in_date, earlier)

    def test_in_date_resets_when_a_quant_is_recreated_after_being_fully_depleted(self):
        """ Once a quant is fully delivered away, a later adjustment adding
        the same product back gets today's date, not the old quant's -
        there's no quant left to inherit a stale `in_date` from. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        self._deliver(moves=[(self.product, 1)])

        tomorrow = fields.Datetime.now() + timedelta(days=1)
        with self.mock_datetime_and_now(tomorrow):
            self._receipt(moves=[(self.product, 1)])

            quant = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)
            self.assertEqual(quant.in_date, tomorrow)

    # ---- GS1 barcode ----

    def test_quant_gs1_barcode_and_aggregate_batching(self):
        """ A quant's GS1 barcode encodes its own EAN + quantity (+ lot/
        serial AI if tracked); `get_aggregate_barcodes()` batches several
        quants' barcodes together under a max-length limit, splitting into
        more than one batch once the combined length exceeds it. """
        self.env['ir.config_parameter'].sudo().set_int('stock.agg_barcode_max_length', 400)
        self.env['ir.config_parameter'].sudo().set_str('stock.barcode_separator', ';')
        product_ean13 = self._create_product(name='Product EAN13', barcode='0100011101014')
        product_serial_ean13 = self._create_product(name='Product EAN13 Serial', barcode='0200022202028', tracking='serial')
        product_lot_ean13 = self._create_product(name='Product EAN13 Lot', barcode='0300033303032', tracking='lot')

        serial_numbers = self.env['stock.lot'].create([
            {'product_id': product_serial_ean13.id, 'name': f'tsn-00{i}'} for i in range(8)
        ])
        lot_numbers = self.env['stock.lot'].create([
            {'product_id': product_lot_ean13.id, 'name': f'lot-00{i}'} for i in range(2)
        ])

        serial_vals = [{
            'product_id': product_serial_ean13.id, 'location_id': self.stock_location.id,
            'inventory_quantity': 1, 'lot_id': serial_numbers[i].id,
        } for i in range(8)]
        quants = self.env['stock.quant'].create(serial_vals + [
            {'product_id': product_ean13.id, 'location_id': self.stock_location.id, 'inventory_quantity': 123},
            {'product_id': product_lot_ean13.id, 'location_id': self.stock_location.id, 'inventory_quantity': 15, 'lot_id': lot_numbers[0].id},
            {'product_id': product_lot_ean13.id, 'location_id': self.stock_location.id, 'inventory_quantity': 25, 'lot_id': lot_numbers[1].id},
        ])
        quants.action_apply_inventory()

        quants_ean13 = quants.filtered(lambda q: q.product_id == product_ean13)
        quants_serial = quants.filtered(lambda q: q.product_id == product_serial_ean13)
        quants_lot = quants.filtered(lambda q: q.product_id == product_lot_ean13)

        self.assertEqual(quants_ean13._get_gs1_barcode(), '01001000111010143000000123')
        self.assertEqual(quants_serial[3]._get_gs1_barcode(), '010020002220202821tsn-003')
        self.assertEqual(quants_lot[1]._get_gs1_barcode(), '0100300033303032300000002510lot-001')

        aggregate_barcodes = quants.sorted(lambda q: q.product_id.id).get_aggregate_barcodes()
        self.assertEqual(len(aggregate_barcodes), 1)
        self.assertEqual(
            aggregate_barcodes[0],
            "01001000111010143000000123;010020002220202821tsn-000;010020002220202821tsn-001;"
            "010020002220202821tsn-002;010020002220202821tsn-003;010020002220202821tsn-004;"
            "010020002220202821tsn-005;010020002220202821tsn-006;010020002220202821tsn-007;"
            "0100300033303032300000001510lot-000;0100300033303032300000002510lot-001\t"
        )

        # Lower the max length: the same 11 quants now need 2 batches.
        self.env['ir.config_parameter'].sudo().set_str('stock.barcode_separator', '|')
        self.env['ir.config_parameter'].sudo().set_int('stock.agg_barcode_max_length', 160)
        aggregate_barcodes = quants.sorted(lambda q: q.product_id.id).get_aggregate_barcodes()
        self.assertEqual(len(aggregate_barcodes), 2)
        for aggregate_barcode in aggregate_barcodes:
            self.assertLessEqual(len(aggregate_barcode), 160)
        self.assertEqual(
            aggregate_barcodes[0],
            "01001000111010143000000123|010020002220202821tsn-000|010020002220202821tsn-001|"
            "010020002220202821tsn-002|010020002220202821tsn-003|010020002220202821tsn-004\t"
        )
        self.assertEqual(
            aggregate_barcodes[1],
            "010020002220202821tsn-005|010020002220202821tsn-006|010020002220202821tsn-007|"
            "0100300033303032300000001510lot-000|0100300033303032300000002510lot-001\t"
        )

    def test_gs1_barcode_falls_back_for_non_gs1_compliant_barcodes(self):
        """ A product whose own barcode isn't a valid GS1/EAN still gets a
        (shorter, AI-only) GS1 barcode for its quant - the product barcode
        itself is used as-is instead of encoded as a GTIN. """
        self.env['ir.config_parameter'].sudo().set_int('stock.agg_barcode_max_length', 400)
        self.env['ir.config_parameter'].sudo().set_str('stock.barcode_separator', ';')
        product = self._create_product(name='Product', barcode='PRODUCT-TEST')
        product_serial = self._create_product(name='Product Serial', barcode='PRODUCT-SN', tracking='serial')
        product_lot = self._create_product(name='Product Lot', barcode='PRODUCT-LN', tracking='lot')

        serial_numbers = self.env['stock.lot'].create([
            {'product_id': product_serial.id, 'name': f'tsn-00{i}'} for i in range(8)
        ])
        lot_numbers = self.env['stock.lot'].create([
            {'product_id': product_lot.id, 'name': f'lot-00{i}'} for i in range(2)
        ])

        serial_vals = [{
            'product_id': product_serial.id, 'location_id': self.stock_location.id,
            'inventory_quantity': 1, 'lot_id': serial_numbers[i].id,
        } for i in range(8)]
        quants = self.env['stock.quant'].create(serial_vals + [
            {'product_id': product.id, 'location_id': self.stock_location.id, 'inventory_quantity': 123},
            {'product_id': product_lot.id, 'location_id': self.stock_location.id, 'inventory_quantity': 15, 'lot_id': lot_numbers[0].id},
            {'product_id': product_lot.id, 'location_id': self.stock_location.id, 'inventory_quantity': 25, 'lot_id': lot_numbers[1].id},
        ])
        quants.action_apply_inventory()

        quants_product = quants.filtered(lambda q: q.product_id == product)
        quants_serial = quants.filtered(lambda q: q.product_id == product_serial)
        quants_lot = quants.filtered(lambda q: q.product_id == product_lot)

        self.assertEqual(quants_product._get_gs1_barcode(), '')
        self.assertEqual(quants_serial[3]._get_gs1_barcode(), '21tsn-003')
        self.assertEqual(quants_lot[1]._get_gs1_barcode(), '300000002510lot-001')

        aggregate_barcodes = quants.sorted(lambda q: q.product_id.id).get_aggregate_barcodes()
        self.assertEqual(len(aggregate_barcodes), 1)
        self.assertEqual(
            aggregate_barcodes[0],
            "PRODUCT-TEST;PRODUCT-SN;21tsn-000;21tsn-001;21tsn-002;21tsn-003;21tsn-004;"
            "21tsn-005;21tsn-006;21tsn-007;PRODUCT-LN;300000001510lot-000;300000002510lot-001\t"
        )

    # ---- Relocate wizard ----

    def test_relocate_wizard_assigns_a_package_to_a_quant(self):
        """ The relocate wizard can assign a destination package to a quant
        that has none yet. """
        self._enable_packages()
        package = self.env['stock.package'].create({'name': 'Pack'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        quant = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)

        wizard = Form.from_action(self.env(user=self.user_stock_manager), quant.action_stock_quant_relocate())
        wizard.dest_package_id = package
        action = wizard.save().action_relocate_quants()

        self.assertEqual(action['res_model'], 'stock.quant')
        relocated = self.env['stock.quant']._gather(self.product, self.stock_location, package_id=package, strict=True)
        self.assertEqual(relocated.package_id, package)

    def test_relocate_wizard_moves_a_packed_quant_to_a_new_location(self):
        """ The relocate wizard can move a packed quant to a new location,
        keeping its package. """
        self._enable_packages()
        package = self.env['stock.package'].create({'name': 'Pack'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10, package_id=package)
        quant = self.env['stock.quant']._gather(self.product, self.stock_location, package_id=package, strict=True)
        child_loc = self._create_location('Child')

        wizard = Form.from_action(self.env(user=self.user_stock_manager), quant.action_stock_quant_relocate())
        self.assertFalse(wizard.is_partial_package)
        wizard.dest_location_id = child_loc
        wizard.save().action_relocate_quants()

        relocated = self.env['stock.quant']._gather(self.product, child_loc, package_id=package, strict=True)
        self.assertEqual(relocated.package_id, package)

    def test_relocate_wizard_flags_an_incomplete_package_as_partial(self):
        """ Relocating only some of a package's quants (not all the
        products it holds) flags the wizard as a partial-package move. """
        self._enable_packages()
        package = self.env['stock.package'].create({'name': 'Pack'})
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10, package_id=package)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 10, package_id=package)
        quant = self.env['stock.quant']._gather(self.product, self.stock_location, package_id=package, strict=True)

        wizard = Form.from_action(self.env(user=self.user_stock_manager), quant.action_stock_quant_relocate())
        self.assertTrue(wizard.is_partial_package)

    def test_relocate_wizard_keeps_a_reserved_package_reserved(self):
        """ Relocating a package reserved by a confirmed delivery doesn't
        disturb that reservation - the delivery keeps its link to the
        package after the move. """
        self._enable_packages()
        package = self.env['stock.package'].create({'name': 'Pack'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10, package_id=package)
        quant = self.env['stock.quant']._gather(self.product, self.stock_location, package_id=package, strict=True)

        delivery = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery.action_confirm()
        self.assertEqual(delivery.state, 'assigned')
        self.assertEqual(delivery.move_line_ids.result_package_id, package)

        wizard = Form.from_action(self.env(user=self.user_stock_manager), quant.action_stock_quant_relocate())
        child_loc = self._create_location('Child')
        wizard.dest_location_id = child_loc
        wizard.save().action_relocate_quants()

        relocated = self.env['stock.quant']._gather(self.product, child_loc, package_id=package, strict=True)
        self.assertEqual(relocated.package_id, package)
        self.assertEqual(package.picking_ids, delivery)

    def test_relocating_preserves_each_deliverys_own_reservation_share(self):
        """ Relocating a quant that's split across two deliveries' reserved
        move lines doesn't reshuffle which delivery gets what - each
        delivery's own reserved share just moves with it. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 8)
        first_delivery = self._deliver(moves=[(self.product, 5)], validate=False)
        second_delivery = self._deliver(moves=[(self.product, 3)], validate=False)
        (first_delivery | second_delivery).action_confirm()

        self.assertEqual(first_delivery.move_line_ids.quantity, 5)
        self.assertEqual(second_delivery.move_line_ids.quantity, 3)

        quant = self.env['stock.quant']._gather(self.product, self.stock_location, strict=True)
        child_loc = self._create_location('Child')
        wizard = Form.from_action(self.env(user=self.user_stock_manager), quant.action_stock_quant_relocate())
        wizard.dest_location_id = child_loc
        wizard.save().action_relocate_quants()

        self.assertEqual(first_delivery.move_line_ids.location_id, child_loc)
        self.assertEqual(first_delivery.move_line_ids.quantity, 5)
        self.assertEqual(second_delivery.move_line_ids.location_id, child_loc)
        self.assertEqual(second_delivery.move_line_ids.quantity, 3)


@tagged('-at_install', 'post_install')
class TestInventoryAdjustmentTour(HttpCase):
    """ Browser tours for the inventory-count view - needs a real page, not
    just the ORM. """

    def test_apply_all_works_right_after_typing_the_last_entrys_quantity(self):
        """ The "Apply All" button on the inventory-count view works for
        every new entry, even when it's pressed immediately after typing
        the last entry's quantity, without clicking anywhere else first
        (a focus-out that never had the chance to fire shouldn't lose that
        last entry's count). """
        self.env['product.product'].create([
            {'name': 'Product 1', 'is_storable': True},
            {'name': 'Product 2', 'is_storable': True},
        ])
        menu = self.env.ref('stock.menu_action_inventory_tree')
        url = f'/odoo/stock.quant?menu_id={menu.id}'

        # A bigger window so the "Apply All" button is visible without scrolling.
        self.browser_size = '1920,1080'
        self.start_tour(url, 'test_inventory_adjustment_apply_all', login='admin', timeout=60)
