# Part of Odoo. See LICENSE file for full copyright and licensing details.
from datetime import datetime

from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nKrSaleStockMonthlyConsolidation(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('kr')
    def setUpClass(cls):
        cls.startClassPatcher(freeze_time('2026-12-15'))
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('sales_team.group_sale_salesman')
        cls.env.user.group_ids |= cls.env.ref('stock.group_stock_user')
        cls.env.user.tz = 'Europe/Brussels'
        cls.goods = cls.env['product.product'].create({
            'name': "Goods",
            'type': 'consu',
            'invoice_policy': 'delivery',
            'taxes_id': [Command.set(cls.env['account.chart.template'].ref('l10n_kr_Sales_10').ids)],
        })

    def _create_order(self, quantity, product=None):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({'product_id': (product or self.goods).id, 'product_uom_qty': quantity})],
        })
        order.action_confirm()
        return order

    def _deliver(self, order, quantity, date):
        picking = order.picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel'))
        picking.move_ids.write({'quantity': quantity, 'picked': True})
        picking._action_done()
        picking.move_ids.date = date

    def _return(self, order, quantity, date):
        return_picking = order.picking_ids.filtered(lambda picking: picking.state == 'done')[:1]._create_return()
        return_picking.move_ids.write({'product_uom_qty': quantity, 'quantity': quantity, 'picked': True})
        return_picking._action_done()
        return_picking.move_ids.date = date

    def _wizard_model(self, orders):
        return self.env['sale.advance.payment.inv'].with_context(active_model='sale.order', active_ids=orders.ids)

    def _invoice(self, orders, supply_up_to):
        wizard = self._wizard_model(orders).create({'l10n_kr_supply_up_to': supply_up_to})
        return wizard._create_invoices(wizard.sale_order_ids)

    def _has_warning(self, orders, supply_up_to):
        wizard = Form(self._wizard_model(orders))
        wizard.l10n_kr_supply_up_to = supply_up_to
        return wizard.l10n_kr_has_uninvoiced_previous_supply

    def test_goods_invoiced_up_to_supply_date(self):
        partly_delivered_order = self._create_order(10)
        # 31 October 23:30 in Korea.
        self._deliver(partly_delivered_order, 6, datetime(2026, 10, 31, 14, 30))
        # Still 31 October in Brussels, already 1 November in Korea.
        self._deliver(partly_delivered_order, 4, datetime(2026, 10, 31, 15, 30))
        later_order = self._create_order(2)
        self._deliver(later_order, 2, datetime(2026, 11, 10, 3))
        goods_on_order = self.env['product.product'].create({
            'name': "Goods on order",
            'type': 'consu',
            'invoice_policy': 'order',
        })
        undelivered_order = self._create_order(1, product=goods_on_order)

        invoice = self._invoice(partly_delivered_order + later_order + undelivered_order, '2026-10-31')

        self.assertRecordValues(invoice, [{'invoice_date': fields.Date.to_date('2026-10-31')}])
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'sale_line_ids': partly_delivered_order.order_line.ids, 'quantity': 6},
            {'sale_line_ids': undelivered_order.order_line.ids, 'quantity': 1},
        ])
        # The quantities left to invoice are back to the standard ones.
        self.assertRecordValues((partly_delivered_order + later_order).order_line, [
            {'qty_invoiced': 6, 'qty_to_invoice': 4},
            {'qty_invoiced': 0, 'qty_to_invoice': 2},
        ])

    def test_return_not_netted(self):
        returned_order = self._create_order(5)
        self._deliver(returned_order, 5, datetime(2026, 10, 10, 3))
        other_order = self._create_order(3)
        self._deliver(other_order, 1, datetime(2026, 10, 10, 3))
        self._invoice(returned_order + other_order, '2026-10-31')
        self._return(returned_order, 2, datetime(2026, 11, 10, 3))
        self._deliver(other_order, 2, datetime(2026, 11, 10, 3))

        invoice = self._invoice(returned_order + other_order, '2026-11-30')

        # A return gets its own amended tax invoice: it is not deducted from the monthly one.
        self.assertRecordValues(invoice, [{'move_type': 'out_invoice'}])
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'sale_line_ids': other_order.order_line.ids, 'quantity': 2},
        ])
        self.assertRecordValues(returned_order.order_line, [{'qty_invoiced': 5, 'qty_to_invoice': -2}])

    def test_warning_uninvoiced_previous_months(self):
        october_order = self._create_order(1)
        # 31 October 23:30 in Korea.
        self._deliver(october_order, 1, datetime(2026, 10, 31, 14, 30))
        november_order = self._create_order(1)
        # Still 31 October in Brussels, already 1 November in Korea.
        self._deliver(november_order, 1, datetime(2026, 10, 31, 15, 30))

        self.assertTrue(self._has_warning(october_order + november_order, '2026-11-30'))
        self.assertFalse(self._has_warning(october_order + november_order, '2026-10-31'))
        self.assertFalse(self._has_warning(november_order + self._create_order(1), '2026-11-30'))

        self._invoice(october_order + november_order, '2026-10-31')
        self.assertFalse(self._has_warning(october_order + november_order, '2026-11-30'))
