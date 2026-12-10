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

    def _create_bill(self, **line_values):
        return self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_b.id,
            'invoice_date': self.sale_order.date_order,
            'invoice_line_ids': [Command.create({
                'product_id': self.company_data['product_order_cost'].id,
                'quantity': 2.0,
                'price_unit': 100.0,
                'analytic_distribution': {self.analytic_account.id: 100},
                **line_values,
            })],
        })

    def _post_reinvoiced(self, moves):
        def _sale_determine_order(move_lines):
            return dict.fromkeys(move_lines.ids, self.sale_order)

        # Patch the final class: bridge modules override this method, some without calling super.
        with patch.object(self.registry['account.move.line'], '_sale_determine_order', _sale_determine_order):
            moves.action_post()
        moves.invalidate_recordset(['sale_order_count'])

    def _get_reinvoice_messages(self, record):
        return record.message_ids.filtered(lambda m: m.body and 'for invoicing to the customer' in m.body)

    def test_vendor_bill_links_reinvoiced_sale_order(self):
        bill = self._create_bill()
        self.assertEqual(bill.sale_order_count, 0)

        self._post_reinvoiced(bill)

        self.assertTrue(self.sale_order.order_line.filtered('is_expense'), "The bill product is re-invoiced")
        self.assertEqual(bill.sale_order_count, 1)
        action = bill.action_view_source_sale_orders()
        self.assertEqual(action['res_id'], self.sale_order.id)
        self.assertFalse(action['context']['create'])

        bill_message = self._get_reinvoice_messages(bill)
        self.assertEqual(len(bill_message), 1)
        self.assertIn('Products added to', bill_message.body)
        self.assertRegex(bill_message.body, f"data-oe-model=[\"']sale.order[\"'] data-oe-id=[\"']{self.sale_order.id}[\"']")
        self.assertIn(self.sale_order.name, bill_message.body)
        order_message = self._get_reinvoice_messages(self.sale_order)
        self.assertEqual(len(order_message), 1)
        self.assertIn('Products added from', order_message.body)
        self.assertRegex(order_message.body, f"data-oe-model=[\"']account.move[\"'] data-oe-id=[\"']{bill.id}[\"']")
        self.assertIn(bill.name, order_message.body)

        bill.button_draft()
        bill.invalidate_recordset(['sale_order_count'])
        self.assertEqual(bill.sale_order_count, 0, "The link follows the analytic lines of the posted bill")

    def test_vendor_bill_one_message_per_sale_order(self):
        bill = self._create_bill()
        bill.invoice_line_ids = [Command.create({
            'product_id': self.company_data['product_delivery_cost'].id,
            'quantity': 1.0,
            'price_unit': 50.0,
            'analytic_distribution': {self.analytic_account.id: 100},
        })]

        self._post_reinvoiced(bill)

        self.assertEqual(len(self._get_reinvoice_messages(bill)), 1)
        self.assertEqual(len(self._get_reinvoice_messages(self.sale_order)), 1)

    def test_sale_order_links_reinvoiced_vendor_bills(self):
        self.assertEqual(self.sale_order.reinvoiced_vendor_bill_count, 0)
        bill_1, bill_2 = self._create_bill(), self._create_bill()

        self._post_reinvoiced(bill_1)

        self.sale_order.invalidate_recordset(['reinvoiced_vendor_bill_count'])
        self.assertEqual(self.sale_order.reinvoiced_vendor_bill_count, 1)
        action = self.sale_order.action_view_reinvoiced_vendor_bills()
        self.assertEqual(action['res_id'], bill_1.id)
        self.assertFalse(action['context']['create'])

        self._post_reinvoiced(bill_2)

        self.sale_order.invalidate_recordset(['reinvoiced_vendor_bill_count'])
        self.assertEqual(self.sale_order.reinvoiced_vendor_bill_count, 2)
        action = self.sale_order.action_view_reinvoiced_vendor_bills()
        self.assertEqual(action['name'], 'Vendor Bills')
        self.assertCountEqual(action['domain'][0][2], (bill_1 | bill_2).ids)
        self.assertIn('No vendor bills found.', action['help'])

    def test_customer_invoice_not_reinvoiced(self):
        invoice = self.sale_order._create_invoices()
        invoice.action_post()
        self.assertEqual(invoice.sale_order_count, 1)
        self.assertFalse(self._get_reinvoice_messages(invoice))
