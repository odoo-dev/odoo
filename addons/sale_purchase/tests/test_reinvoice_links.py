# Part of Odoo. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.sale.tests.common import TestSaleCommon


@tagged('post_install', '-at_install')
class TestReinvoiceLinks(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.analytic_plan = cls.env['account.analytic.plan'].create({'name': 'Plan'})
        cls.analytic_account = cls.env['account.analytic.account'].create({
            'name': 'Reinvoice Account',
            'plan_id': cls.analytic_plan.id,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner_a.id,
            'order_line': [Command.create({'product_id': cls.company_data['product_order_no'].id})],
        })
        cls.sale_order.action_confirm()
        cls.purchase_order = cls.env['purchase.order'].create({
            'partner_id': cls.partner_b.id,
            'order_line': [Command.create({
                'product_id': cls.company_data['product_order_cost'].id,
                'product_qty': 2.0,
                'price_unit': 100.0,
            })],
        })
        cls.purchase_order.button_confirm()

    def _create_bill(self, purchase_line=None):
        return self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_b.id,
            'invoice_date': self.sale_order.date_order,
            'invoice_line_ids': [Command.create({
                'product_id': self.company_data['product_order_cost'].id,
                'quantity': 2.0,
                'price_unit': 100.0,
                'analytic_distribution': {self.analytic_account.id: 100},
                'purchase_line_id': purchase_line and purchase_line.id,
            })],
        })

    def _post_reinvoiced(self, moves):
        def _sale_determine_order(move_lines):
            return dict.fromkeys(move_lines.ids, self.sale_order)

        # Patch the final class: bridge modules override this method, some without calling super.
        with patch.object(self.registry['account.move.line'], '_sale_determine_order', _sale_determine_order):
            moves.action_post()
        self.sale_order.invalidate_recordset(['purchase_order_count', 'reinvoiced_vendor_bill_count'])
        self.purchase_order.invalidate_recordset(['sale_order_count', 'has_sale_order'])

    def _get_reinvoice_messages(self, record):
        return record.message_ids.filtered(lambda m: m.body and 'for invoicing to the customer' in m.body)

    def test_purchase_order_links_reinvoiced_sale_order(self):
        self.assertEqual(self.purchase_order.sale_order_count, 0)
        bill = self._create_bill(self.purchase_order.order_line)

        self._post_reinvoiced(bill)

        self.assertEqual(self.purchase_order.sale_order_count, 1)
        self.assertFalse(self.purchase_order.has_sale_order, "The re-invoiced order is not a source of the purchase")
        action = self.purchase_order.action_view_sale_orders()
        self.assertEqual(action['res_id'], self.sale_order.id)
        self.assertFalse(action['context']['create'])

        self.assertEqual(self.sale_order.purchase_order_count, 1)
        action = self.sale_order.action_view_purchase_orders()
        self.assertEqual(action['res_id'], self.purchase_order.id)
        self.assertFalse(action['context']['create'])
        self.assertEqual(self.sale_order.reinvoiced_vendor_bill_count, 0, "The purchase order already shows the bill")

        purchase_message = self._get_reinvoice_messages(self.purchase_order)
        self.assertEqual(len(purchase_message), 1)
        self.assertIn('Products added to', purchase_message.body)
        self.assertIn(self.sale_order.name, purchase_message.body)
        self.assertEqual(len(self._get_reinvoice_messages(bill)), 1)
        order_message = self._get_reinvoice_messages(self.sale_order)
        self.assertEqual(len(order_message), 1, "The sales order names the purchase order, not its bill as well")
        self.assertIn('Products added from', order_message.body)
        self.assertRegex(order_message.body, f"data-oe-model=[\"']purchase.order[\"'] data-oe-id=[\"']{self.purchase_order.id}[\"']")
        self.assertIn(self.purchase_order.name, order_message.body)

    def test_vendor_bill_without_purchase_order(self):
        bill = self._create_bill()

        self._post_reinvoiced(bill)

        self.assertEqual(self.sale_order.purchase_order_count, 0)
        self.assertEqual(self.sale_order.reinvoiced_vendor_bill_count, 1)
        self.assertEqual(self.purchase_order.sale_order_count, 0)
        self.assertFalse(self._get_reinvoice_messages(self.purchase_order))
