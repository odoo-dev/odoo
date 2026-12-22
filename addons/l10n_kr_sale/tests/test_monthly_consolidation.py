# Part of Odoo. See LICENSE file for full copyright and licensing details.
from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nKrSaleMonthlyConsolidation(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('kr')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('sales_team.group_sale_salesman')
        ChartTemplate = cls.env['account.chart.template']
        cls.tax_10 = ChartTemplate.ref('l10n_kr_Sales_10')
        cls.tax_0 = ChartTemplate.ref('l10n_kr_Sales_0')
        cls.tax_exempt = ChartTemplate.ref('l10n_kr_Sales_tf')
        cls.product_10, cls.product_0, cls.product_exempt = cls.env['product.product'].create([
            {'name': name, 'type': 'service', 'invoice_policy': 'order', 'taxes_id': [Command.set(tax.ids)]}
            for name, tax in (("Taxable", cls.tax_10), ("Zero-rated", cls.tax_0), ("Exempt", cls.tax_exempt))
        ])

    def _create_order(self, *products, section=False):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': (
                [Command.create({'name': "Section", 'display_type': 'line_section'})] if section else []
            ) + [Command.create({'product_id': product.id}) for product in products],
        })
        order.action_confirm()
        return order

    def _wizard_model(self, orders):
        return self.env['sale.advance.payment.inv'].with_context(active_model='sale.order', active_ids=orders.ids)

    def _invoice(self, orders, **values):
        wizard = self._wizard_model(orders).create({'l10n_kr_supply_up_to': '2026-11-30', **values})
        return wizard._create_invoices(wizard.sale_order_ids)

    def test_default_supply_up_to_in_korean_time(self):
        self.env.user.tz = 'Europe/Brussels'
        orders = self._create_order(self.product_10) + self._create_order(self.product_10)
        # Still 30 November in Brussels, already 1 December in Korea.
        with freeze_time('2026-11-30 15:30:00'):
            wizard = Form(self._wizard_model(orders))
        self.assertEqual(wizard.l10n_kr_supply_up_to, fields.Date.to_date('2026-11-30'))
        self.assertTrue(wizard.l10n_kr_split_by_tax_group)

    def test_split_by_tax_group(self):
        order_1 = self._create_order(self.product_10, self.product_exempt, section=True)
        order_2 = self._create_order(self.product_0, self.product_10)
        invoices = self._invoice(order_1 + order_2)

        self.assertRecordValues(invoices, [{'invoice_date': fields.Date.to_date('2026-11-30')}] * 3)
        self.assertEqual(
            [invoice.invoice_line_ids.mapped(lambda line: (line.display_type, line.tax_ids)) for invoice in invoices],
            [
                [('product', self.tax_10), ('product', self.tax_10)],
                [('product', self.tax_exempt)],
                [('product', self.tax_0)],
            ],
        )
        self.assertEqual(set((order_1 + order_2).mapped('invoice_status')), {'invoiced'})

    def test_no_split_when_unticked(self):
        order_1 = self._create_order(self.product_10, self.product_exempt)
        order_2 = self._create_order(self.product_0)
        invoice = self._invoice(order_1 + order_2, l10n_kr_split_by_tax_group=False)
        self.assertRecordValues(invoice, [{'invoice_date': fields.Date.to_date('2026-11-30')}])
        self.assertEqual(invoice.invoice_line_ids.tax_ids, self.tax_10 + self.tax_exempt + self.tax_0)

    def test_split_combo(self):
        combo_10, combo_exempt = self.env['product.combo'].create([
            {'name': "Taxable", 'combo_item_ids': [Command.create({'product_id': self.product_10.id})]},
            {'name': "Exempt", 'combo_item_ids': [Command.create({'product_id': self.product_exempt.id})]},
        ])
        combo_product = self.env['product.product'].create({
            'name': "Combo",
            'type': 'combo',
            'combo_ids': [Command.set((combo_10 + combo_exempt).ids)],
        })
        order_1 = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({'product_id': combo_product.id})],
        })
        combo_line = order_1.order_line
        order_1.order_line = [
            Command.create({
                'product_id': combo.combo_item_ids.product_id.id,
                'combo_item_id': combo.combo_item_ids.id,
                'linked_line_id': combo_line.id,
            })
            for combo in combo_10 + combo_exempt
        ]
        order_1.action_confirm()
        order_2 = self._create_order(self.product_10)
        invoices = self._invoice(order_1 + order_2)

        # The combo header goes with the first of its items only, as it carries the invoiced quantity of the combo line.
        self.assertEqual(
            [invoice.invoice_line_ids.mapped(lambda line: (line.display_type, line.tax_ids)) for invoice in invoices],
            [
                [('line_section', self.env['account.tax']), ('product', self.tax_10), ('product', self.tax_10)],
                [('product', self.tax_exempt)],
            ],
        )
        self.assertEqual(combo_line.qty_invoiced, 1)
        self.assertEqual(order_1.invoice_status, 'invoiced')
