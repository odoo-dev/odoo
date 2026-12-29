# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import HttpCase, tagged

# Browser tours: only for flows too complex to mock (many records and server
# calls interacting), and checking the database state the flow leaves behind.
# Anything else in the client is covered by the Hoot tests (static/tests/).


@tagged('-at_install', 'post_install')
class TestStockTours(HttpCase):
    """ Browser tours of the stock client, run against a real server and
    database. """

    def test_new_detailed_operation_line_respects_unsaved_quantity_changes(self):
        """ A new move line added through the detailed-operations popup
        only offers as much of a lot as isn't already claimed by the
        popup's own unsaved edits - the real remaining quantity, not just
        what the database still shows for that lot. """
        warehouse = self.env.ref('stock.warehouse0')
        product_lot = self.env['product.product'].create({
            'name': 'Product Lot', 'is_storable': True, 'tracking': 'lot',
        })
        lot_1, lot_2, lot_3 = self.env['stock.lot'].create([
            {'name': 'LOT001', 'product_id': product_lot.id, 'company_id': warehouse.company_id.id},
            {'name': 'LOT002', 'product_id': product_lot.id, 'company_id': warehouse.company_id.id},
            {'name': 'LOT003', 'product_id': product_lot.id, 'company_id': warehouse.company_id.id},
        ])
        self.env['stock.quant']._update_available_quantity(product_lot, warehouse.lot_stock_id, quantity=10, lot_id=lot_1)
        self.env['stock.quant']._update_available_quantity(product_lot, warehouse.lot_stock_id, quantity=15, lot_id=lot_2)
        self.env['stock.quant']._update_available_quantity(product_lot, warehouse.lot_stock_id, quantity=10, lot_id=lot_3)
        partner = self.env['res.partner'].create({'name': 'Bob'})
        delivery = self.env['stock.picking'].create({
            'picking_type_id': warehouse.out_type_id.id,
            'partner_id': partner.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'move_ids': [Command.create({
                'product_id': product_lot.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': self.env.ref('stock.stock_location_customers').id,
                'product_uom_qty': 20,
            })],
        })
        delivery.action_confirm()
        self.assertRecordValues(delivery.move_line_ids, [
            {'lot_id': lot_1.id, 'quantity': 10.0},
            {'lot_id': lot_2.id, 'quantity': 10.0},
        ])
        # Pick the move first, so the lines the tour adds come in picked.
        delivery.move_ids.picked = True

        self.env.ref('base.user_admin').write({
            'group_ids': [Command.link(self.env.ref('stock.group_production_lot').id)],
        })
        url = f'/odoo/action-stock.action_picking_tree_incoming/{delivery.id}'
        self.start_tour(url, 'test_add_new_line_in_detailled_op', login='admin', timeout=100)

        self.assertRecordValues(delivery.move_line_ids.sorted('quantity'), [
            {'quantity': 2.0, 'lot_id': lot_1.id, 'picked': True},
            {'quantity': 3.0, 'lot_id': lot_1.id, 'picked': True},
            {'quantity': 15.0, 'lot_id': lot_2.id, 'picked': True},
        ])
