from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.models.account_document_tax_mixin import AccountDocumentTaxMixin
from odoo.addons.sale.tests.common import TestSaleCommon


@tagged('post_install', '-at_install')
class TestSaleDocumentTax(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vat = cls.company_data['default_tax_sale']
        cls.document_tax_group = cls.env['account.tax.group'].create({'name': "Document-wide taxes"})
        cls.document_tax_1, cls.document_tax_2 = cls.env['account.tax'].create([
            {
                'name': f"Document {amount}%",
                'amount': amount,
                'tax_group_id': cls.document_tax_group.id,
            }
            for amount in (1, 2)
        ])
        cls.product = cls.company_data['product_service_order']
        cls.product_item = cls.product.copy({
            'name': "Product with its own document-wide tax",
            'taxes_id': [Command.set((cls.vat + cls.document_tax_1).ids)],
        })

    def setUp(self):
        super().setUp()
        document_tax_group = self.document_tax_group

        def _get_document_tax_domain(document):
            if document._get_document_tax_type_tax_use() == 'sale':
                return [('tax_group_id', '=', document_tax_group.id)]
            return None

        self.patch(AccountDocumentTaxMixin, '_get_document_tax_domain', _get_document_tax_domain)

    def test_apply_on_quotation_and_invoice(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [
                Command.create({'product_id': product.id, 'price_unit': 100.0, 'tax_ids': [Command.set(taxes.ids)]})
                for product, taxes in [
                    (self.product, self.vat),
                    (self.product, self.vat),
                    (self.product, self.vat),
                    (self.product_item, self.vat + self.document_tax_1),
                ]
            ],
        })
        self.assertTrue(order.document_tax_domain)

        order.apply_document_tax(self.document_tax_2.id)
        order.order_line[1].tax_ids = self.vat
        expected_taxes = [
            {'tax_ids': (self.vat + self.document_tax_2).ids},
            {'tax_ids': self.vat.ids},
            {'tax_ids': (self.vat + self.document_tax_2).ids},
            {'tax_ids': (self.vat + self.document_tax_1).ids},
        ]
        self.assertRecordValues(order.order_line, expected_taxes)
        self.assertEqual(order.document_tax_id, self.document_tax_2)

        # New lines get the document-wide tax.
        order.order_line = [Command.create({'product_id': self.product.id, 'price_unit': 100.0})]
        self.assertEqual(order.order_line[-1].tax_ids, self.document_tax_2)
        expected_taxes.append({'tax_ids': self.document_tax_2.ids})

        order.action_confirm()
        with self.assertRaisesRegex(UserError, "only be applied on all the lines of a draft document"):
            order.apply_document_tax(self.document_tax_1.id)

        invoice = order._create_invoices()
        self.assertRecordValues(invoice.invoice_line_ids, expected_taxes)
