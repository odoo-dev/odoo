# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form

from odoo.addons.stock.tests.common import TestStockCommon


class TestBatchWave(TestStockCommon):
    """ `stock.picking.batch` built by hand: the "Add to batch" wizards on
    pickings and on move lines, the batch form, the batch's own fields,
    validation, wave splitting, packing and naming.
    """

    _test_user_groups = ('stock.group_stock_user', 'stock.group_stock_picking_batch')

    # ---- Manual creation ----

    def test_add_pickings_to_a_new_or_existing_batch(self):
        """ The "Add to batch" wizard puts the selected pickings in a new
        batch of their picking type, or in an existing one. A new batch is
        confirmed (`in_progress`) unless the wizard's "Draft" option is
        ticked. """
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_4 = self._deliver(moves=[(self.product, 10)], validate=False)
        (delivery_1 | delivery_2 | delivery_3 | delivery_4).action_confirm()

        batch = self._add_pickings_to_batch(delivery_1 | delivery_2, user_id=self.user_stock_user.id)

        self.assertRecordValues(batch, [{
            'is_wave': False,
            'picking_ids': (delivery_1 | delivery_2).ids,
            'picking_type_id': self.picking_type_out.id,
            'user_id': self.user_stock_user.id,
            'state': 'in_progress',
        }])

        self._add_pickings_to_batch(delivery_3, batch=batch)
        draft_batch = self._add_pickings_to_batch(delivery_4, is_create_draft=True)

        self.assertEqual(batch.picking_ids, delivery_1 | delivery_2 | delivery_3)
        self.assertEqual(draft_batch.state, 'draft')

    def test_add_lines_to_a_new_or_existing_wave(self):
        """ The "Add to batch" wizard on move lines puts the selected move
        lines in a new wave of the same picking type, confirmed
        (`in_progress`), or in an existing wave. A picking whose move lines are
        all selected joins the wave whole, without being split. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 20)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False)
        (delivery_1 | delivery_2).action_confirm()

        wave = self._add_lines_to_wave(delivery_1.move_line_ids, user_id=self.user_stock_user.id)

        self.assertRecordValues(wave, [{
            'is_wave': True,
            'picking_ids': delivery_1.ids,
            'picking_type_id': self.picking_type_out.id,
            'user_id': self.user_stock_user.id,
            'state': 'in_progress',
        }])

        self._add_lines_to_wave(delivery_2.move_line_ids, wave=wave)

        self.assertRecordValues(wave, [{
            'picking_ids': (delivery_1 | delivery_2).ids,
            'move_line_ids': (delivery_1 | delivery_2).move_line_ids.ids,
        }])

    def test_batch_rejects_incompatible_pickings(self):
        """ A batch only holds pickings of one picking type that are waiting,
        confirmed or ready. Draft pickings are accepted only while the batch is
        a draft. Both "Add to batch" wizards raise on a selection mixing a
        receipt and a delivery, and a done or draft picking can't join a
        confirmed batch. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 11)
        receipt = self._receipt(moves=[(self.product, 10)], validate=False)
        delivery = self._deliver(moves=[(self.product, 10)], validate=False)
        (receipt | delivery).action_confirm()
        done_delivery = self._deliver(moves=[(self.product, 1)])
        draft_delivery = self._deliver(moves=[(self.product, 1)], validate=False)
        batch = self._add_pickings_to_batch(delivery)

        with self.assertRaises(UserError):
            self._add_pickings_to_batch(receipt | delivery)
        with self.assertRaises(UserError):
            self._add_lines_to_wave((receipt | delivery).move_line_ids)
        with self.assertRaises(UserError), Form(batch) as batch_form:
            batch_form.picking_ids.add(done_delivery)
        with self.assertRaises(UserError), Form(batch) as batch_form:
            batch_form.picking_ids.add(draft_delivery)

    # ---- Batch lifecycle and fields ----

    def test_batch_scheduled_date_is_the_earliest_picking_date(self):
        """ A batch's `scheduled_date` is the earliest `scheduled_date` of its
        pickings, and is recomputed when pickings are added, removed or
        rescheduled. The pickings keep their own dates. """
        now = fields.Datetime.now()
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now - timedelta(days=2))
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now - timedelta(days=3))
        delivery_3 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now - timedelta(days=4))
        (delivery_1 | delivery_2 | delivery_3).action_confirm()

        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        self.assertEqual(batch.scheduled_date, delivery_2.scheduled_date)

        self._add_pickings_to_batch(delivery_3, batch=batch)
        self.assertEqual(batch.scheduled_date, delivery_3.scheduled_date)

        with Form(batch) as batch_form:
            batch_form.picking_ids.remove(id=delivery_3.id)
        self.assertEqual(batch.scheduled_date, delivery_2.scheduled_date)

        with Form(delivery_1) as delivery_form:
            delivery_form.scheduled_date = now - timedelta(days=5)
        self.assertEqual(batch.scheduled_date, delivery_1.scheduled_date)
        self.assertRecordValues(delivery_1 | delivery_2 | delivery_3, [
            {'scheduled_date': now - timedelta(days=5)},
            {'scheduled_date': now - timedelta(days=3)},
            {'scheduled_date': now - timedelta(days=4)},
        ])

    def test_emptying_or_cancelling_a_batch(self):
        """ Removing the last picking of a confirmed batch cancels the batch. A
        draft batch emptied the same way stays a draft. Cancelling a batch
        removes its pickings from the batch without cancelling the pickings.
        Moving the last picking of a confirmed batch to another batch with the
        "Add to batch" wizard cancels the batch it left. An emptied batch has
        no scheduled date. """
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_4 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_5 = self._deliver(moves=[(self.product, 1)], validate=False)
        (delivery_1 | delivery_2 | delivery_3 | delivery_4 | delivery_5).action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        draft_batch = self._add_pickings_to_batch(delivery_3, is_create_draft=True)
        cancelled_batch = self._add_pickings_to_batch(delivery_4)
        left_batch = self._add_pickings_to_batch(delivery_5)

        with Form(batch) as batch_form:
            batch_form.picking_ids.remove(id=delivery_1.id)
        self.assertEqual(batch.state, 'in_progress')

        with Form(batch) as batch_form:
            batch_form.picking_ids.remove(id=delivery_2.id)
        with Form(draft_batch) as batch_form:
            batch_form.picking_ids.remove(id=delivery_3.id)
        cancelled_batch.action_cancel()
        new_batch = self._add_pickings_to_batch(delivery_5)

        self.assertRecordValues(batch | draft_batch | cancelled_batch | left_batch, [
            {'state': 'cancel', 'picking_ids': [], 'scheduled_date': False},
            {'state': 'draft', 'picking_ids': [], 'scheduled_date': False},
            {'state': 'cancel', 'picking_ids': [], 'scheduled_date': False},
            {'state': 'cancel', 'picking_ids': [], 'scheduled_date': False},
        ])
        self.assertRecordValues(delivery_4 | delivery_5, [
            {'state': 'confirmed', 'batch_id': False},
            {'state': 'confirmed', 'batch_id': new_batch.id},
        ])

    def test_batch_is_done_or_cancelled_with_its_pickings(self):
        """ A batch's state follows its pickings when they are handled one by
        one: the batch is done once its last picking is validated, and
        cancelled once all its pickings are cancelled. A picking validated
        while other pickings of the batch are still open leaves the batch. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 2)
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_4 = self._deliver(moves=[(self.product, 1)], validate=False)
        (delivery_1 | delivery_2).action_confirm()
        (delivery_3 | delivery_4).action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        cancelled_batch = self._add_pickings_to_batch(delivery_3 | delivery_4)

        self._validate_picking(delivery_1, confirm=False, assign=False)
        self.assertRecordValues(batch, [{'state': 'in_progress', 'picking_ids': delivery_2.ids}])

        self._validate_picking(delivery_2, confirm=False, assign=False)
        (delivery_3 | delivery_4).action_cancel()

        self.assertRecordValues(batch | cancelled_batch, [
            {'state': 'done', 'picking_ids': delivery_2.ids},
            {'state': 'cancel', 'picking_ids': (delivery_3 | delivery_4).ids},
        ])

    def test_batch_responsible_propagates_to_its_pickings(self):
        """ A picking in a batch always has the batch's responsible
        (`user_id`). A picking added to a batch that has no responsible has
        its responsible cleared, even if the picking had one before. Setting
        or clearing the batch's responsible later does the same on every
        picking in the batch. """
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False)
        (delivery_1 | delivery_2).action_confirm()
        self.assertEqual((delivery_1 | delivery_2).user_id, self.user_stock_manager)

        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        self.assertRecordValues(delivery_1 | delivery_2, [{'user_id': False}, {'user_id': False}])

        batch.user_id = self.user_stock_user
        self.assertRecordValues(delivery_1 | delivery_2, [
            {'user_id': self.user_stock_user.id},
            {'user_id': self.user_stock_user.id},
        ])

        batch.user_id = False
        self.assertRecordValues(delivery_1 | delivery_2, [{'user_id': False}, {'user_id': False}])

    def test_merge_batches(self):
        """ Merging batches moves the pickings of all selected batches into the
        first selected batch and deletes the other batches. The merged batch
        takes the description, responsible and `scheduled_date` of the batch
        with the earliest date, a batch whose date was cleared doesn't count.
        Merging needs at least two batches, all in the same state. """
        now = fields.Datetime.now()
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now)
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now - timedelta(days=1))
        delivery_3 = self._deliver(moves=[(self.product, 1)], validate=False, scheduled_date=now)
        (delivery_1 | delivery_2 | delivery_3).action_confirm()
        batch_1 = self._add_pickings_to_batch(delivery_1, description='Great batch')
        batch_2 = self._add_pickings_to_batch(
            delivery_2, description='Amazing batch', user_id=self.user_stock_user.id, is_create_draft=True)
        batch_3 = self._add_pickings_to_batch(delivery_3, description='Other batch')

        with self.assertRaises(UserError):
            batch_1.action_merge()
        with self.assertRaises(UserError):
            (batch_1 | batch_2).action_merge()

        batch_2.action_confirm()
        with Form(batch_3) as batch_form:
            batch_form.scheduled_date = False
        (batch_1 | batch_2 | batch_3).action_merge()

        self.assertRecordValues(batch_1, [{
            'picking_ids': (delivery_1 | delivery_2 | delivery_3).ids,
            'description': 'Amazing batch',
            'user_id': self.user_stock_user.id,
            'scheduled_date': delivery_2.scheduled_date,
        }])
        self.assertFalse((batch_2 | batch_3).exists())

    def test_batch_transfer_quantity_and_details_stay_in_sync(self):
        """ From a batch, the user opens one of its transfers and changes the
        quantity of a picked move, then opens the move's details and changes
        the quantity of its move line, then changes the move's quantity again.
        Once saved, the move's quantity and its move line's quantity are the
        same, whichever of the two the user edited last. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 50)
        transfer = self._deliver(moves=[(self.product, 1)], validate=False)
        transfer.action_confirm()
        transfer.move_ids.picked = True
        self._add_pickings_to_batch(transfer)
        move = transfer.move_ids

        with Form(transfer, view='stock.stock_picking_view_form_from_batch') as transfer_form:
            with transfer_form.move_ids.edit(0) as move_form:
                move_form.quantity = 7
        self.assertEqual(move.move_line_ids.quantity, 7)

        with Form.from_action(self.env, move.with_context(show_picking=True).action_show_details()) as details_form:
            with details_form.move_line_ids.edit(0) as line_form:
                line_form.quantity = 2
        self.assertEqual(move.quantity, 2)

        with Form(transfer, view='stock.stock_picking_view_form_from_batch') as transfer_form:
            with transfer_form.move_ids.edit(0) as move_form:
                move_form.quantity = 7
        self.assertEqual(move.move_line_ids.quantity, 7)

    # ---- Batch validation ----

    def test_validate_a_batch_with_nothing_picked(self):
        """ Validating a batch where nothing is marked `picked` processes
        everything reserved, as validating a single picking does: a fully
        reserved picking is done, a partly reserved picking is done too after
        a single backorder question for the whole batch, and a picking with
        nothing reserved leaves the batch unprocessed. Keeping the backorder
        leaves it confirmed, outside any batch. A done batch can't be
        deleted. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 15)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 10)], validate=False)
        # Confirmed one by one, so the stock is reserved in this order.
        delivery_1.action_confirm()
        delivery_2.action_confirm()
        delivery_3.action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2 | delivery_3)

        self._process_backorder_wizard(batch.action_done(), cancel_backorder=False)

        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': (delivery_1 | delivery_2).ids}])
        self.assertRecordValues(delivery_1 | delivery_2 | delivery_3, [
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'confirmed', 'batch_id': False},
        ])
        self.assertEqual(delivery_2.move_ids.quantity, 5)
        self.assertRecordValues(delivery_2.backorder_ids, [{'state': 'confirmed', 'batch_id': False}])
        self.assertEqual(delivery_2.backorder_ids.move_ids.product_uom_qty, 5)
        with self.assertRaises(UserError):
            batch.unlink()

    def test_validate_a_batch_with_nothing_picked_and_backorder_declined(self):
        """ Same batch shape as above, but declining the backorder question
        instead of keeping it: no backorder is created at all for the partly
        reserved picking - it's just done for what it picked. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 15)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 10)], validate=False)
        # Confirmed one by one, so the stock is reserved in this order.
        delivery_1.action_confirm()
        delivery_2.action_confirm()
        delivery_3.action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2 | delivery_3)

        self._process_backorder_wizard(batch.action_done(), cancel_backorder=True)

        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': (delivery_1 | delivery_2).ids}])
        self.assertRecordValues(delivery_1 | delivery_2 | delivery_3, [
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'confirmed', 'batch_id': False},
        ])
        self.assertEqual(delivery_2.move_ids.quantity, 5)
        self.assertFalse(delivery_2.backorder_ids)
        with self.assertRaises(UserError):
            batch.unlink()

    def test_validate_a_batch_with_some_picked(self):
        """ Once something in a batch is marked `picked`, validating the batch
        only processes the pickings with a picked quantity, and a partly picked
        picking gets a backorder for the rest. The other pickings leave the
        batch, but only once the backorder question is answered. A move
        marked `picked` with a quantity of 0 counts as not picked and loses its
        `picked` flag: a delivery goes back to waiting for stock, a receipt
        stays ready. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 40)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_3 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_4 = self._deliver(moves=[(self.product, 10)], validate=False)
        (delivery_1 | delivery_2 | delivery_3 | delivery_4).action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2 | delivery_3 | delivery_4)
        delivery_1.move_ids.picked = True
        delivery_2.move_ids.quantity = 4
        delivery_2.move_ids.picked = True
        delivery_4.move_ids.quantity = 0
        delivery_4.move_ids.picked = True

        action = batch.action_done()
        self.assertEqual(batch.picking_ids, delivery_1 | delivery_2 | delivery_3 | delivery_4)
        self._process_backorder_wizard(action)

        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': (delivery_1 | delivery_2).ids}])
        self.assertRecordValues(delivery_1 | delivery_2 | delivery_3 | delivery_4, [
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'done', 'batch_id': batch.id},
            {'state': 'assigned', 'batch_id': False},
            {'state': 'confirmed', 'batch_id': False},
        ])
        self.assertEqual(delivery_2.backorder_ids.move_ids.product_uom_qty, 6)
        self.assertFalse(delivery_4.move_ids.picked)

        receipt_1 = self._receipt(moves=[(self.product, 2)], validate=False)
        receipt_2 = self._receipt(moves=[(self.product, 3)], validate=False)
        (receipt_1 | receipt_2).action_confirm()
        receipts_batch = self._add_pickings_to_batch(receipt_1 | receipt_2)
        receipt_2.move_ids.quantity = 0
        receipts_batch.move_ids.picked = True

        receipts_batch.action_done()

        self.assertRecordValues(receipts_batch, [{'state': 'done', 'picking_ids': receipt_1.ids}])
        self.assertRecordValues(receipt_2, [{'state': 'assigned', 'batch_id': False}])
        self.assertRecordValues(receipt_2.move_ids, [{'quantity': 0, 'picked': False}])

    def test_unpicked_picking_stays_unbatched_after_manual_batch_validation(self):
        """ Validating a manually-built batch where one picking is `picked`
        and the other isn't takes the unpicked picking out of the batch - it
        just leaves and stays unbatched, rather than joining a new one on
        its own (that's auto-batching's job, not manual's). """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 40)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        (delivery_1 | delivery_2).action_confirm()
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        self.assertEqual(batch.picking_ids, delivery_1 | delivery_2)

        delivery_1.move_ids.quantity = 4
        delivery_1.move_ids.picked = True
        action = batch.action_done()
        self._process_backorder_wizard(action)

        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': delivery_1.ids}])
        self.assertFalse(delivery_2.batch_id)

    # ---- Wave splitting ----

    def test_wave_takes_only_the_selected_move_lines(self):
        """ Adding some move lines of a picking to a wave moves those move
        lines to a new picking in the wave, a copy of the original picking with
        the same `scheduled_date`. A move whose lines are all selected moves
        whole to the new picking. A move with only some lines selected is
        split: the new move gets the selected quantity, in the product's UoM
        when that quantity isn't a whole number of the move's UoM. The original
        picking keeps the unselected move lines and stays out of the wave. """
        shelf_1 = self._create_location('Shelf 1')
        shelf_2 = self._create_location('Shelf 2')
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, shelf_1, 4)
        self.env['stock.quant']._update_available_quantity(self.product, shelf_2, 2)
        self.env['stock.quant']._update_available_quantity(other_product, shelf_1, 5)
        scheduled_date = datetime(2025, 1, 1)
        delivery = self._deliver(
            moves=[(self.product, 1, self.uom_pack_6), (other_product, 5)], validate=False,
            scheduled_date=scheduled_date)
        delivery.action_confirm()
        pack_move = delivery.move_ids.filtered(lambda move: move.product_id == self.product)
        other_move = delivery.move_ids.filtered(lambda move: move.product_id == other_product)
        shelf_1_line = pack_move.move_line_ids.filtered(lambda line: line.location_id == shelf_1)
        shelf_2_line = pack_move.move_line_ids.filtered(lambda line: line.location_id == shelf_2)

        wave = self._add_lines_to_wave(other_move.move_line_ids | shelf_2_line)

        new_picking = wave.picking_ids
        self.assertNotEqual(new_picking, delivery)
        self.assertRecordValues(new_picking, [{
            'scheduled_date': scheduled_date,
            'move_line_ids': (other_move.move_line_ids | shelf_2_line).ids,
        }])
        self.assertEqual(other_move.picking_id, new_picking)
        self.assertRecordValues(shelf_2_line.move_id, [{
            'picking_id': new_picking.id,
            'uom_id': self.uom_unit.id,
            'product_uom_qty': 2,
        }])
        self.assertRecordValues(pack_move, [{
            'picking_id': delivery.id,
            'uom_id': self.uom_pack_6.id,
            'product_uom_qty': 0.67,
            'move_line_ids': shelf_1_line.ids,
        }])
        self.assertFalse(delivery.batch_id)

    def test_selecting_every_line_of_a_picking(self):
        """ Selecting every move line of a picking adds the picking itself to
        the wave, unreserved demand included, as long as each move of the
        picking has something reserved. A move with nothing reserved has no
        line to select: that move stays in the original picking, out of the
        wave, and the picking's other moves go to a new picking in the wave. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 10)
        delivery_1 = self._deliver(moves=[(self.product, 15), (other_product, 5)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 5), (other_product, 5)], validate=False)
        # Confirmed one by one, so the stock of the first product goes to delivery_1.
        delivery_1.action_confirm()
        delivery_2.action_confirm()
        unreserved_move = delivery_2.move_ids.filtered(lambda move: move.product_id == self.product)
        reserved_move = delivery_2.move_ids.filtered(lambda move: move.product_id == other_product)
        self.assertRecordValues(delivery_1.move_ids | unreserved_move, [
            {'product_uom_qty': 15, 'quantity': 10},
            {'product_uom_qty': 5, 'quantity': 5},
            {'product_uom_qty': 5, 'quantity': 0},
        ])

        wave = self._add_lines_to_wave((delivery_1 | delivery_2).move_line_ids)

        self.assertEqual(wave.picking_ids, delivery_1 | reserved_move.picking_id)
        self.assertRecordValues(delivery_1.move_ids, [
            {'product_uom_qty': 15, 'quantity': 10},
            {'product_uom_qty': 5, 'quantity': 5},
        ])
        self.assertNotEqual(reserved_move.picking_id, delivery_2)
        self.assertRecordValues(delivery_2, [{'move_ids': unreserved_move.ids, 'batch_id': False}])

    def test_wave_takes_part_of_a_move_added_by_hand(self):
        """ Move lines added by hand on a ready delivery make a move with no
        demand. Putting one of those move lines in a wave splits the move: the
        new move in the wave gets the selected quantity as demand, and the
        original move keeps the other move lines with a demand of 0, not
        below. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 15)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 1)
        delivery = self._deliver(moves=[(other_product, 1)], validate=False)
        delivery.action_confirm()
        added_lines = self.env['stock.move.line']
        for _ in range(3):
            added_lines |= self.env['stock.move.line'].create({
                'picking_id': delivery.id,
                'product_id': self.product.id,
                'uom_id': self.product.uom_id.id,
                'quantity': 5,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })
        added_move = added_lines.move_id
        self.assertRecordValues(added_move, [{'product_uom_qty': 0, 'quantity': 15}])

        wave = self._add_lines_to_wave(added_lines[0])

        self.assertRecordValues(added_lines[0].move_id | added_move, [
            {'picking_id': wave.picking_ids.id, 'product_uom_qty': 5, 'quantity': 5},
            {'picking_id': delivery.id, 'product_uom_qty': 0, 'quantity': 10},
        ])

    def test_new_move_never_joins_a_wave_picking(self):
        """ A new move sharing a `stock.reference` (e.g. a line added to a
        confirmed sale order) normally joins the open picking it matches. Once
        that picking is in a wave, the picking no longer receives new moves:
        the next new move gets a picking of its own. """
        reference = self.env['stock.reference'].create({'name': 'SO001'})
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 10)
        delivery = self._create_picking(self.picking_type_out, moves=[{
            'product_id': self.product.id,
            'product_uom_qty': 2,
            'uom_id': self.product.uom_id.id,
            'reference_ids': [Command.link(reference.id)],
        }])
        delivery.action_confirm()

        # The test user has the batch setting, without it waves are not
        # excluded (`stock.move._search_picking_for_assignation_domain()`).
        first_added_move = self._out_move(
            other_product, validate=False, product_uom_qty=2, reference_ids=[Command.link(reference.id)])
        first_added_move.with_user(self.env.user)._action_confirm()
        self.assertEqual(first_added_move.picking_id, delivery)

        wave = self._add_lines_to_wave(delivery.move_line_ids)
        self.assertEqual(wave.picking_ids, delivery)

        second_added_move = self._out_move(
            other_product, validate=False, product_uom_qty=3, reference_ids=[Command.link(reference.id)])
        second_added_move.with_user(self.env.user)._action_confirm()

        self.assertTrue(second_added_move.picking_id)
        self.assertNotEqual(second_added_move.picking_id, delivery)
        self.assertFalse(second_added_move.picking_id.batch_id)

    # ---- Put in pack ----

    def test_put_in_pack_across_the_batch_pickings(self):
        """ `action_put_in_pack()` on a batch packs the move lines of all the
        batch's pickings into one package. When those move lines go to
        different destinations, the user first picks one destination for the
        whole package in a wizard, and the package ends at that destination
        once the batch is validated. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 10)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(other_product, 10)], validate=False)
        batch = self._add_pickings_to_batch(delivery_1 | delivery_2)
        customer_address = self._create_location(
            'Customer Address', parent_location=self.customer_location, usage='customer')
        batch.move_line_ids.quantity = 5
        delivery_1.move_line_ids.location_dest_id = customer_address

        destination_action = batch.action_put_in_pack()
        destination_wizard = self.env['stock.package.destination'].browse(destination_action['res_id'])
        destination_wizard.location_dest_id = self.customer_location
        package = destination_wizard.action_done()

        self.assertRecordValues(delivery_1.move_line_ids | delivery_2.move_line_ids, [
            {'result_package_id': package.id},
            {'result_package_id': package.id},
        ])

        backorder_action = batch.action_done()
        self._process_backorder_wizard(backorder_action)

        self.assertRecordValues(delivery_1 | delivery_2, [{'state': 'done'}, {'state': 'done'}])
        self.assertEqual(package.location_id, self.customer_location)

    def test_put_in_pack_on_one_picking_of_a_batch(self):
        """ `action_put_in_pack()` on one picking of a batch only packs that
        picking's move lines, not the move lines of the batch's other pickings. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 10)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 10)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False)
        delivery_2 = self._deliver(moves=[(other_product, 10)], validate=False)
        self._add_pickings_to_batch(delivery_1 | delivery_2)

        package = delivery_1.action_put_in_pack()

        self.assertRecordValues(delivery_1.move_line_ids | delivery_2.move_line_ids, [
            {'result_package_id': package.id},
            {'result_package_id': False},
        ])

    def test_batch_estimates_shipping_weight_and_volume_from_packages_and_loose_lines(self):
        """ A batch estimates its shipping weight and volume from its
        packages (the package type's base weight and dimensions) and its
        loose move lines (product weight times quantity). One package can
        hold move lines of several pickings of the batch, each picking moving
        only its own quantity out of it. """
        self.product.with_user(self.user_stock_manager).weight = 10
        other_product = self._create_product(name='Other Product', weight=15)
        package_type = self.env['stock.package.type'].with_user(self.user_stock_manager).create({
            'name': 'Big Box',
            'base_weight': 10,
            'packaging_length': 1000,
            'width': 1000,
            'height': 100,
        })
        package = self.env['stock.package'].create({'package_type_id': package_type.id})
        shelf_1 = self._create_location('Shelf 1')
        shelf_2 = self._create_location('Shelf 2')
        self.env['stock.quant']._update_available_quantity(self.product, shelf_1, 10, package_id=package)
        self.env['stock.quant']._update_available_quantity(other_product, shelf_1, 10)
        transfer_1 = self._create_picking(
            self.picking_type_int, moves=[(self.product, 3), (other_product, 3)],
            location_id=shelf_1.id, location_dest_id=shelf_2.id)
        transfer_2 = self._create_picking(
            self.picking_type_int, moves=[(self.product, 7), (other_product, 7)],
            location_id=shelf_1.id, location_dest_id=shelf_2.id)
        batch = self._add_pickings_to_batch(transfer_1 | transfer_2)
        product_lines = batch.move_line_ids.filtered(lambda line: line.product_id == self.product)
        product_lines.result_package_id = package

        batch.action_done()

        self.assertRecordValues((transfer_1 | transfer_2).move_ids, [
            {'state': 'done', 'quantity': 3},
            {'state': 'done', 'quantity': 3},
            {'state': 'done', 'quantity': 7},
            {'state': 'done', 'quantity': 7},
        ])
        self.assertEqual(product_lines.result_package_id, package)
        self.assertRecordValues(batch, [{
            'estimated_shipping_weight': 10 + 10 * 10 + 10 * 15,
            'estimated_shipping_volume': 0.1,
        }])

    # ---- Naming ----

    def test_batch_name_from_sequence_prefix(self):
        """ A batch is named from the `picking.batch` sequence, with its
        picking type's `sequence_code` inserted before the number. With a
        sequence prefix without any "/", the picking type's code goes
        in front instead, and the batch's chatter warns that the sequence
        is misconfigured. """
        batch_sequence = self.quick_ref('stock.seq_picking_batch').with_user(self.user_stock_manager)
        type_prefix = self.picking_type_out.sequence_code
        delivery_1 = self._deliver(moves=[(self.product, 1)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False)
        (delivery_1 | delivery_2).action_confirm()

        batch_sequence.prefix = 'BATCH/test/2026/'
        batch = self._add_pickings_to_batch(delivery_1)

        self.assertTrue(batch.name.startswith(f'BATCH/test/2026/{type_prefix}'))

        batch_sequence.prefix = 'BATCH-'
        # Created from the batch form without a picking type, the batch is
        # named once its first picking gives it one.
        batch = Form(self.env['stock.picking.batch']).save()
        with Form(batch) as batch_form:
            batch_form.picking_ids.add(delivery_2)

        self.assertTrue(batch.name.startswith(f'{type_prefix}BATCH-'))
        self.assertIn("The sequence 'picking.batch' is misconfigured", batch.message_ids[0].body)


class TestBatchWaveAuto(TestStockCommon):
    """ Automatic batches and waves (`batch_creation_type = 'auto'` on the
    picking type): which ready pickings get batched and when, how move lines
    are sorted into waves as soon as they're reserved, and what happens to the
    batches and waves once their pickings are validated or backordered. """

    _test_user_groups = ('stock.group_stock_user', 'stock.group_stock_picking_batch')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._enable_batch()
        (cls.picking_type_in | cls.picking_type_out).with_user(cls.user_stock_manager).write({
            'batch_creation_type': 'auto',
            'batch_group_by_partner': True,
        })

    # ---- Auto batch ----

    def test_auto_batch_by_contact(self):
        """ With `batch_group_by_partner`, pickings are batched as they get
        confirmed: the two pickings of one contact share a batch, and the
        picking alone for its contact gets a batch of its own. A new batch
        takes the responsible of the picking whose confirmation created the
        batch. Validating a batched picking on its own takes that picking out
        of the batch. With Auto-confirm off, a new batch stays a draft and
        later pickings join only a draft batch, never one in progress. """
        partner_1, partner_2 = self.env['res.partner'].with_user(self.user_stock_manager).create(
            [{'name': 'Partner 1'}, {'name': 'Partner 2'}])
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 32)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner_1.id)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner_2.id)
        delivery_3 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner_1.id)

        (delivery_1 | delivery_2 | delivery_3).action_confirm()

        self.assertEqual(delivery_1.batch_id.picking_ids, delivery_1 | delivery_3)
        self.assertRecordValues(delivery_2.batch_id, [{
            'picking_ids': delivery_2.ids,
            'user_id': self.user_stock_manager.id,
        }])

        batch = delivery_1.batch_id
        self._validate_picking(delivery_1, confirm=False, assign=False)

        self.assertFalse(delivery_1.batch_id)
        self.assertEqual(batch.picking_ids, delivery_3)

        self.picking_type_out.with_user(self.user_stock_manager).batch_auto_confirm = False
        delivery_4 = self._deliver(moves=[(self.product, 1)], validate=False, partner_id=partner_1.id)
        delivery_4.action_confirm()
        delivery_5 = self._deliver(moves=[(self.product, 1)], validate=False, partner_id=partner_1.id)
        delivery_5.action_confirm()

        self.assertRecordValues(delivery_4.batch_id, [{'state': 'draft', 'picking_ids': (delivery_4 | delivery_5).ids}])
        self.assertEqual(batch.picking_ids, delivery_3)

    def test_picking_joins_a_batch_once_stock_arrives(self):
        """ Only a ready picking is batched: a delivery confirmed without
        stock waits outside any batch, and joins a batch as soon as part of
        the stock arrives, even with only part of its demand reserved. """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        delivery = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        delivery.action_confirm()
        self.assertRecordValues(delivery, [{'state': 'confirmed', 'batch_id': False}])

        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 4)
        delivery.action_assign()

        self.assertEqual(delivery.state, 'assigned')
        self.assertEqual(delivery.move_ids.state, 'partially_available')
        self.assertEqual(delivery.batch_id.picking_ids, delivery)

    def test_picking_joins_a_batch_once_a_partial_quantity_is_set_by_hand(self):
        """ Same as above, but the partial reservation comes from the user
        setting a quantity by hand instead of stock arriving. """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        delivery = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        delivery.action_confirm()
        self.assertRecordValues(delivery, [{'state': 'confirmed', 'batch_id': False}])

        delivery.move_ids.quantity = 1

        self.assertEqual(delivery.state, 'assigned')
        self.assertEqual(delivery.move_ids.state, 'partially_available')
        self.assertEqual(delivery.batch_id.picking_ids, delivery)

    def test_backorder_joins_the_auto_batch(self):
        """ A batched picking validated on its own with a backorder leaves the
        batch, and the backorder takes the picking's place in the batch. A
        picking confirmed later for the same contact joins that same batch. """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        receipt_1 = self._receipt(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        receipt_2 = self._receipt(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        (receipt_1 | receipt_2).action_confirm()
        batch = receipt_1.batch_id
        self.assertEqual(batch.picking_ids, receipt_1 | receipt_2)

        self._validate_picking(receipt_1, quantities={receipt_1.move_ids: 4}, confirm=False, assign=False)

        backorder = receipt_1.backorder_ids
        self.assertRecordValues(receipt_1, [{'state': 'done', 'batch_id': False}])
        self.assertEqual(batch.picking_ids, receipt_2 | backorder)

        receipt_3 = self._receipt(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        receipt_3.action_confirm()

        self.assertEqual(batch.picking_ids, receipt_2 | backorder | receipt_3)

    def test_backorder_of_a_validated_batch_goes_to_another_batch(self):
        """ When a whole batch is validated with a backorder, the backorder
        can't join the batch being validated: the backorder goes to a new batch
        and the validated batch is done. """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        receipt_1 = self._receipt(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        receipt_2 = self._receipt(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        (receipt_1 | receipt_2).action_confirm()
        batch = receipt_1.batch_id
        receipt_1.move_ids.quantity = 4

        action = batch.action_done()
        self._process_backorder_wizard(action)

        backorder = receipt_1.backorder_ids
        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': (receipt_1 | receipt_2).ids}])
        self.assertNotEqual(backorder.batch_id, batch)
        self.assertEqual(backorder.batch_id.picking_ids, backorder)

    def test_unpicked_picking_is_auto_batched_again_after_batch_validation(self):
        """ Validating a batch where one picking is `picked` and the other
        isn't takes the unpicked picking out of the batch. With auto
        batching, the unpicked picking lands right away in another batch,
        together with the picked picking's backorder. """
        partner = self.env['res.partner'].with_user(self.user_stock_manager).create({'name': 'Partner'})
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 40)
        delivery_1 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        delivery_2 = self._deliver(moves=[(self.product, 10)], validate=False, partner_id=partner.id)
        (delivery_1 | delivery_2).action_confirm()
        batch = delivery_1.batch_id
        self.assertEqual(batch.picking_ids, delivery_1 | delivery_2)

        delivery_1.move_ids.quantity = 4
        delivery_1.move_ids.picked = True
        action = batch.action_done()
        self._process_backorder_wizard(action)

        self.assertRecordValues(batch, [{'state': 'done', 'picking_ids': delivery_1.ids}])
        self.assertNotEqual(delivery_2.batch_id, batch)
        self.assertEqual(delivery_2.batch_id.picking_ids, delivery_2 | delivery_1.backorder_ids)

    def test_auto_batch_by_source_and_destination_location(self):
        """ In a three-step reception, each next step's pickings are batched
        as they become ready after the previous step: the quality control
        pickings by their common source location (`batch_group_by_src_loc`,
        Input), then the storage pickings by their common destination
        location (`batch_group_by_dest_loc`, Stock). """
        self.warehouse.with_user(self.user_stock_manager).reception_steps = 'three_steps'
        self.warehouse.qc_type_id.with_user(self.user_stock_manager).write({
            'batch_creation_type': 'auto',
            'batch_group_by_src_loc': True,
        })
        self.warehouse.store_type_id.with_user(self.user_stock_manager).write({
            'batch_creation_type': 'auto',
            'batch_group_by_dest_loc': True,
        })
        receipt_1 = self._receipt(moves=[(self.product, 1)])
        receipt_2 = self._receipt(moves=[(self.product, 1)])

        quality_checks = (receipt_1 | receipt_2).move_ids.move_dest_ids.picking_id
        quality_batch = quality_checks.batch_id
        self.assertEqual(len(quality_checks), 2)
        self.assertEqual(quality_batch.picking_ids, quality_checks)

        quality_batch.action_done()

        storages = quality_checks.move_ids.move_dest_ids.picking_id
        self.assertEqual(len(storages), 2)
        self.assertEqual(storages.batch_id.picking_ids, storages)
        self.assertNotEqual(storages.batch_id, quality_batch)

    # ---- Auto wave ----

    def test_auto_wave_by_contact_and_location(self):
        """ Grouping by contact and by location (`wave_location_ids`) makes
        one wave per contact with only the move lines taken from the wave
        location, the other lines staying out of any wave. Each wave is named
        after its contact and location. Since a wave option is set, the
        deliveries themselves aren't put in a plain auto batch. A delivery
        reserved later for the same contact and location joins the open wave. """
        shelf_1 = self._create_location('Shelf 1')
        shelf_2 = self._create_location('Shelf 2')
        product_2 = self._create_product(name='Product 2')
        self.env['stock.quant']._update_available_quantity(self.product, shelf_1, 1)
        self.env['stock.quant']._update_available_quantity(product_2, shelf_2, 4)
        self.picking_type_out.with_user(self.user_stock_manager).write({
            'wave_group_by_location': True,
            'wave_location_ids': [Command.set(shelf_2.ids)],
        })
        partner_1, partner_2 = self.env['res.partner'].with_user(self.user_stock_manager).create(
            [{'name': 'Partner 1'}, {'name': 'Partner 2'}])
        delivery_1 = self._deliver(moves=[
            {'product_id': self.product.id, 'product_uom_qty': 1, 'location_id': shelf_1.id},
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf_2.id},
        ], validate=False, partner_id=partner_1.id)
        shelf_1_move = delivery_1.move_ids.filtered(lambda move: move.product_id == self.product)
        shelf_2_move = delivery_1.move_ids.filtered(lambda move: move.product_id == product_2)
        delivery_2 = self._deliver(moves=[
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf_2.id},
        ], validate=False, partner_id=partner_1.id)
        delivery_3 = self._deliver(moves=[
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf_2.id},
        ], validate=False, partner_id=partner_2.id)

        (delivery_1 | delivery_2 | delivery_3).action_confirm()

        partner_1_wave = delivery_2.move_line_ids.batch_id
        self.assertRecordValues(partner_1_wave, [{
            'is_wave': True,
            'move_line_ids': (shelf_2_move.move_line_ids | delivery_2.move_line_ids).ids,
            'description': f'Partner 1, {shelf_2.complete_name}',
        }])
        partner_2_wave = delivery_3.move_line_ids.batch_id
        self.assertRecordValues(partner_2_wave, [{
            'is_wave': True,
            'move_line_ids': delivery_3.move_line_ids.ids,
            'description': f'Partner 2, {shelf_2.complete_name}',
        }])
        self.assertFalse(shelf_1_move.move_line_ids.batch_id)
        self.assertFalse(delivery_1.batch_id)

        delivery_4 = self._deliver(moves=[
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf_2.id},
        ], validate=False, partner_id=partner_1.id)
        delivery_4.action_confirm()

        self.assertEqual(delivery_4.move_line_ids.batch_id, partner_1_wave)
        self.assertEqual(
            partner_1_wave.move_line_ids,
            shelf_2_move.move_line_ids | delivery_2.move_line_ids | delivery_4.move_line_ids,
        )

    def test_auto_wave_by_nearest_parent_location(self):
        """ With nested wave locations (Stock and its Shelf), each move line
        joins the wave of the nearest wave location above the move line's
        location: the Shelf's lines (its bin included) in one wave named after
        the Shelf, whatever the delivery's contact, the Stock line in another.
        A line outside every wave location stays out of any wave. """
        shelf = self._create_location('Shelf')
        shelf_bin = self._create_location('Shelf Bin', parent_location=shelf)
        outside_stock = self._create_location('Outside Stock', parent_location=self.warehouse.view_location_id)
        product_2 = self._create_product(name='Product 2')
        product_3 = self._create_product(name='Product 3')
        product_4 = self._create_product(name='Product 4')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        self.env['stock.quant']._update_available_quantity(product_2, shelf, 2)
        self.env['stock.quant']._update_available_quantity(product_3, shelf_bin, 1)
        self.env['stock.quant']._update_available_quantity(product_4, outside_stock, 1)
        self.picking_type_out.with_user(self.user_stock_manager).write({
            'batch_group_by_partner': False,
            'wave_group_by_location': True,
            'wave_location_ids': [Command.set((self.stock_location | shelf).ids)],
        })
        partner_1, partner_2 = self.env['res.partner'].with_user(self.user_stock_manager).create(
            [{'name': 'Partner 1'}, {'name': 'Partner 2'}])
        delivery = self._deliver(moves=[
            {'product_id': self.product.id, 'product_uom_qty': 1, 'location_id': self.stock_location.id},
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf.id},
            {'product_id': product_3.id, 'product_uom_qty': 1, 'location_id': shelf_bin.id},
            {'product_id': product_4.id, 'product_uom_qty': 1, 'location_id': outside_stock.id},
        ], validate=False, partner_id=partner_1.id)
        other_delivery = self._deliver(moves=[
            {'product_id': product_2.id, 'product_uom_qty': 1, 'location_id': shelf.id},
        ], validate=False, partner_id=partner_2.id)
        stock_move = delivery.move_ids.filtered(lambda move: move.product_id == self.product)
        shelf_moves = delivery.move_ids.filtered(lambda move: move.product_id in product_2 | product_3)
        outside_move = delivery.move_ids.filtered(lambda move: move.product_id == product_4)

        (delivery | other_delivery).action_confirm()

        shelf_wave = shelf_moves.move_line_ids.batch_id
        self.assertRecordValues(shelf_wave, [{
            'is_wave': True,
            'move_line_ids': (shelf_moves.move_line_ids | other_delivery.move_line_ids).ids,
            'description': shelf.complete_name,
        }])
        self.assertEqual(shelf_wave.picking_ids.partner_id, partner_1 | partner_2)
        stock_wave = stock_move.move_line_ids.batch_id
        self.assertRecordValues(stock_wave, [{
            'is_wave': True,
            'move_line_ids': stock_move.move_line_ids.ids,
            'description': self.stock_location.complete_name,
        }])
        self.assertTrue(outside_move.move_line_ids)
        self.assertFalse(outside_move.move_line_ids.batch_id)

    def test_auto_wave_by_country_and_product(self):
        """ Grouping by destination country and by product makes one wave per
        country and product, named after both. The grouping options alone do
        nothing while `batch_creation_type` is manual: only automatic batch
        creation turns the options on. """
        product_2 = self._create_product(name='Product 2')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 4)
        self.env['stock.quant']._update_available_quantity(product_2, self.stock_location, 1)
        us_client, be_client = self.env['res.partner'].with_user(self.user_stock_manager).create([
            {'name': 'US Client', 'country_id': self.quick_ref('base.us').id},
            {'name': 'BE Client', 'country_id': self.quick_ref('base.be').id},
        ])
        self.picking_type_out.with_user(self.user_stock_manager).write({
            'batch_creation_type': 'manual',
            'batch_group_by_partner': False,
            'batch_group_by_destination': True,
            'wave_group_by_product': True,
        })
        manual_delivery = self._deliver(moves=[(self.product, 1)], validate=False, partner_id=us_client.id)
        manual_delivery.action_confirm()
        self.assertEqual(manual_delivery.state, 'assigned')
        self.assertFalse(manual_delivery.move_line_ids.batch_id)

        self.picking_type_out.with_user(self.user_stock_manager).batch_creation_type = 'auto'
        us_delivery_1 = self._deliver(
            moves=[(self.product, 1), (product_2, 1)], validate=False, partner_id=us_client.id)
        us_delivery_2 = self._deliver(moves=[(self.product, 1)], validate=False, partner_id=us_client.id)
        be_delivery = self._deliver(moves=[(self.product, 1)], validate=False, partner_id=be_client.id)
        us_moves = (us_delivery_1 | us_delivery_2).move_ids
        (us_delivery_1 | us_delivery_2 | be_delivery).action_confirm()

        us_lines = us_moves.move_line_ids
        us_product_lines = us_lines.filtered(lambda line: line.product_id == self.product)
        us_product_2_lines = us_lines.filtered(lambda line: line.product_id == product_2)
        self.assertRecordValues(us_product_lines.batch_id, [{
            'is_wave': True,
            'move_line_ids': us_product_lines.ids,
            'description': f'United States, {self.product.display_name}',
        }])
        self.assertEqual(us_product_2_lines.batch_id.move_line_ids, us_product_2_lines)
        self.assertEqual(be_delivery.move_line_ids.batch_id.move_line_ids, be_delivery.move_line_ids)
        waves = us_lines.batch_id | be_delivery.move_line_ids.batch_id
        self.assertEqual(len(waves), 3)

    def test_backorder_lines_form_a_new_wave(self):
        """ Validating a wave that leaves work behind (one move line not
        processed at all, one partly) closes the wave and sorts what's left
        into a new wave, never back into the wave being validated. Check
        Availability on the new wave reserves what is left again. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 4)
        self.picking_type_out.with_user(self.user_stock_manager).write({
            'batch_group_by_partner': False,
            'wave_group_by_product': True,
            'create_backorder': 'always',
        })
        delivery_1 = self._deliver(moves=[(self.product, 2)], validate=False)
        delivery_2 = self._deliver(moves=[(self.product, 2)], validate=False)
        (delivery_1 | delivery_2).action_confirm()
        wave = delivery_1.move_line_ids.batch_id
        self.assertRecordValues(wave, [{'is_wave': True, 'move_line_ids': (delivery_1 | delivery_2).move_line_ids.ids}])

        # Quantities set line by line, as in the wave's detailed operations.
        line_1 = delivery_1.move_line_ids
        line_1.quantity = 0
        delivery_2.move_line_ids.quantity = 1
        wave.action_done()

        self.assertEqual(wave.state, 'done')
        new_wave = delivery_2.backorder_ids.move_line_ids.batch_id
        self.assertNotEqual(new_wave, wave)
        self.assertRecordValues(new_wave, [{'is_wave': True, 'state': 'in_progress'}])
        self.assertEqual(line_1.batch_id, new_wave)
        new_wave.action_assign()
        self.assertRecordValues(new_wave.move_line_ids.sorted('quantity'), [{'quantity': 1}, {'quantity': 2}])
