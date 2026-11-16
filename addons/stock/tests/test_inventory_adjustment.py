# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form

from odoo.addons.stock.tests.common import TestStockCommon


class TestInventoryAdjustment(TestStockCommon):
    """ Inventory adjustments and quant mechanics: counts (apply/revert), direct
    quant CRUD, and relocating stock.
    """

    _test_user_groups = ('stock.group_stock_user',)

    # ---- Applying an adjustment ----

    def test_inventory_adjustment_creates_a_move_from_or_to_the_inventory_loss_location(self):
        """ Counting more than what's on hand creates a move from the
        product's own Inventory Loss location into the counted one;
        counting less creates one the other way around - and until
        applied, the count is just a staged `inventory_quantity`, the real
        `quantity` doesn't move at all. """
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'quantity': 12,
        })

        quant.inventory_quantity = 24
        self.assertEqual(quant.quantity, 12)
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 24)
        move_in = self.env['stock.move'].search([('product_id', '=', self.product.id)])
        self.assertEqual(move_in.location_id, self.product.property_stock_inventory)
        self.assertEqual(move_in.location_dest_id, self.stock_location)

        quant.inventory_quantity = 10
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 10)
        move_out = self.env['stock.move'].search([('product_id', '=', self.product.id)]) - move_in
        self.assertEqual(move_out.location_id, self.stock_location)
        self.assertEqual(move_out.location_dest_id, self.product.property_stock_inventory)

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

    def test_setting_both_quantity_and_inventory_quantity_together_raises(self):
        """ In inventory mode, a user can't set `quantity` directly - only
        `inventory_quantity` (staged until applied) - so creating a quant
        with both set together raises. """
        with self.assertRaises(UserError):
            self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
                'product_id': self.product.id,
                'location_id': self.stock_location.id,
                'quantity': 10,
                'inventory_quantity': 20,
            })

    def test_inventory_report_mode_auto_applies_on_write(self):
        """ `inventory_quantity_auto_apply` (the inventory report's own
        quick-count column) applies immediately on write - no separate
        `action_apply_inventory()` call needed - and each successive count
        still produces its own move line. """
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 1,
        })
        wizard_form = Form(self.env['stock.inventory.adjustment.name'].with_context(default_quant_ids=quant.ids))
        wizard_form.inventory_adjustment_name = 'Inventory Adjustment - Test'
        wizard_form.save().action_apply()

        self.assertTrue(self.env['stock.move'].search([('reference', '=', 'Inventory Adjustment - Test')]))

    # ---- Tracking ----

    def test_assigning_an_owner_through_an_inventory_adjustment(self):
        """ Counting stock on behalf of an explicit owner through an
        inventory adjustment lands it on the resulting quant, same as a
        receipt would. """
        owner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Owner'})
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        lot = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': lot.id,
            'inventory_quantity': 2,
        })

        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()

    def test_adding_an_untracked_quant_alongside_a_tracked_products_lots(self):
        """ Even for a serial-tracked product, an inventory adjustment can
        still add a quant with no lot at all - counted separately from the
        serial-tracked ones, not merged into them. """
        lot = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': lot.id,
            'inventory_quantity': 1,
        }).action_apply_inventory()

        self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()

        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.product_serial.id), ('location_id', '=', self.stock_location.id),
        ])
        self.assertEqual(len(quants), 2)
        self._check_inventory(self.product_serial, {self.stock_location: 11})

    def test_reusing_a_serial_number_elsewhere_only_warns(self):
        """ Re-using a serial number that's already counted somewhere else
        isn't blocked (unlike counting 2 units under one serial in the same
        spot) - it's just flagged with a warning on the UI's onchange. """
        other_location = self._create_location('Other')
        lot = self.env['stock.lot'].with_user(self.user_stock_manager).create({
            'name': 'sn1', 'product_id': self.product_serial.id,
        })
        self.env['stock.quant'].with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': self.stock_location.id,
            'lot_id': lot.id,
            'inventory_quantity': 1,
        }).action_apply_inventory()

        dupe = self.env['stock.quant'].with_context(inventory_mode=True).with_user(self.user_stock_manager).create({
            'product_id': self.product_serial.id,
            'location_id': other_location.id,
            'lot_id': lot.id,
            'inventory_quantity': 1,
        })
        dupe.action_apply_inventory()

        warning = dupe._onchange_serial_number()
        self.assertTrue(warning)
        self.assertIn('warning', warning)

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
        self.env['stock.quant'].with_user(self.user_stock_manager).create(vals)
        self.env['stock.quant'].with_user(self.user_stock_manager).create(dict(vals, inventory_quantity=1))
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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).search([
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

    def test_outdated_inventory_count_auto_corrects_on_rewrite(self):
        """ Instead of going through the conflict wizard, simply re-setting
        the (already outdated) `inventory_quantity` live-recomputes it
        against whatever the quant actually is now. """
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        self.user_stock_manager.sudo().group_ids = [Command.link(self.env.ref('stock.group_production_lot').id)]
        other_location = self._create_location('Other')
        lots = self.env['stock.lot'].with_user(self.user_stock_manager).create([
            {'name': f'sn{i + 1}', 'product_id': self.product_serial.id} for i in range(3)
        ])
        quants = self.env['stock.quant'].with_user(self.user_stock_manager).create([
            {'location_id': self.stock_location.id, 'product_id': self.product_serial.id, 'lot_id': lots[0].id, 'inventory_quantity': 1},
            {'location_id': self.stock_location.id, 'product_id': self.product_serial.id, 'lot_id': lots[1].id, 'inventory_quantity': 1},
            {'location_id': other_location.id, 'product_id': self.product_serial.id, 'lot_id': lots[2].id, 'inventory_quantity': 1},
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

    # ---- Interaction with reservations ----

    def test_inventory_adjustment_frees_and_restores_a_chained_moves_reservation(self):
        """ Counting less than what a downstream move in a chain is
        reserving frees exactly the shortfall (the move falls back to
        partially available); counting the difference back in later gets
        it picked back up automatically on the next assign. """
        pack_location = self._create_location('Pack')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        move_stock_pack = self._create_move(self.product, self.stock_location, pack_location, product_uom_qty=10)
        move_pack_cust = self._create_move(self.product, pack_location, self.customer_location, product_uom_qty=10)
        move_stock_pack.move_dest_ids = [Command.link(move_pack_cust.id)]
        (move_stock_pack + move_pack_cust)._action_confirm()
        self._validate_move(move_stock_pack)
        self.assertEqual(move_pack_cust.state, 'assigned')

        pack_quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', pack_location.id),
        ])
        pack_quant.inventory_quantity = 8
        pack_quant.action_apply_inventory()

        self.assertEqual(move_pack_cust.state, 'partially_available')
        self.assertEqual(move_pack_cust.quantity, 8)

        pack_quant.inventory_quantity = 10
        pack_quant.action_apply_inventory()
        move_pack_cust._action_assign()

        self.assertEqual(move_pack_cust.state, 'assigned')
        self.assertEqual(move_pack_cust.quantity, 10)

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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
        package = self.env['stock.package'].with_user(self.user_stock_manager).create({'name': 'Pack'})
        quant = self.env['stock.quant'].with_user(self.user_stock_manager).create({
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
