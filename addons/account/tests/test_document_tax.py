from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.account.models.account_document_tax_mixin import AccountDocumentTaxMixin
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestDocumentTax(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.document_tax_group = cls.env['account.tax.group'].create({'name': "Document-wide taxes"})
        cls.document_tax_1, cls.document_tax_2, cls.document_tax_3 = cls.env['account.tax'].create([
            {
                'name': f"Document {amount}%",
                'amount': amount,
                'tax_group_id': cls.document_tax_group.id,
            }
            for amount in (1, 2, 5)
        ])
        cls.product_item = cls._create_product(
            name="Product with its own document-wide tax",
            lst_price=100.0,
            taxes_id=[Command.set((cls.tax_sale_a + cls.document_tax_1).ids)],
        )

    def setUp(self):
        super().setUp()
        document_tax_group = self.document_tax_group

        def _get_document_tax_domain(document):
            if document._get_document_tax_type_tax_use() == 'sale':
                return [('tax_group_id', '=', document_tax_group.id)]
            return None

        self.patch(AccountDocumentTaxMixin, '_get_document_tax_domain', _get_document_tax_domain)

    def _create_document(self, lines_taxes, products=None):
        products = products or [self.env['product.product']] * len(lines_taxes)
        return self._create_invoice(invoice_line_ids=[
            self._prepare_invoice_line(price_unit=100.0, product_id=product or None, tax_ids=taxes)
            for product, taxes in zip(products, lines_taxes)
        ])

    def assert_lines_taxes(self, invoice, expected_taxes_per_line):
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'tax_ids': taxes.ids}
            for taxes in expected_taxes_per_line
        ])

    def test_apply_on_all_lines(self):
        vat = self.tax_sale_a
        invoice = self._create_document([vat, vat, vat])
        self.assertTrue(invoice.document_tax_domain)

        invoice.apply_document_tax(self.document_tax_1.id)
        self.assert_lines_taxes(invoice, [vat + self.document_tax_1] * 3)

    def test_change_tax_keeps_excluded_lines(self):
        vat = self.tax_sale_a
        invoice = self._create_document([vat, vat, vat])
        invoice.apply_document_tax(self.document_tax_1.id)
        invoice.invoice_line_ids[1].tax_ids = vat

        invoice.apply_document_tax(self.document_tax_2.id)
        self.assert_lines_taxes(invoice, [
            vat + self.document_tax_2,
            vat,
            vat + self.document_tax_2,
        ])

    def test_remove_tax(self):
        vat = self.tax_sale_a
        invoice = self._create_document([vat, vat])
        invoice.apply_document_tax(self.document_tax_1.id)
        self.assertEqual(invoice.document_tax_id, self.document_tax_1)

        # Selecting the current tax again changes nothing.
        invoice.apply_document_tax(self.document_tax_1.id)
        self.assert_lines_taxes(invoice, [vat + self.document_tax_1] * 2)

        invoice.apply_document_tax(False)
        self.assert_lines_taxes(invoice, [vat, vat])
        self.assertFalse(invoice.document_tax_id)

    def test_item_lines_untouched(self):
        vat = self.tax_sale_a
        invoice = self._create_document(
            [vat + self.document_tax_1, vat],
            products=[self.product_item, self.product_a],
        )
        self.assertFalse(invoice.document_tax_id)

        invoice.apply_document_tax(self.document_tax_2.id)
        self.assert_lines_taxes(invoice, [vat + self.document_tax_1, vat + self.document_tax_2])
        self.assertEqual(invoice.document_tax_id, self.document_tax_2)

        invoice.apply_document_tax(False)
        self.assert_lines_taxes(invoice, [vat + self.document_tax_1, vat])

    def test_mixed_lines(self):
        vat = self.tax_sale_a
        invoice = self._create_document([
            vat + self.document_tax_2,
            vat + self.document_tax_2,
            vat + self.document_tax_1,
            vat,
        ])
        self.assertFalse(invoice.document_tax_id)

        invoice.apply_document_tax(self.document_tax_1.id)
        self.assert_lines_taxes(invoice, [vat + self.document_tax_1] * 3 + [vat])
        self.assertEqual(invoice.document_tax_id, self.document_tax_1)

    def test_new_lines_get_document_tax(self):
        vat = self.tax_sale_a
        invoice = self._create_document([vat, vat])
        invoice.apply_document_tax(self.document_tax_1.id)

        with Form(invoice) as invoice_form:
            with invoice_form.invoice_line_ids.new() as line_form:
                line_form.product_id = self.product_a
            with invoice_form.invoice_line_ids.new() as line_form:
                line_form.product_id = self.product_item
        self.assert_lines_taxes(invoice, [
            vat + self.document_tax_1,
            vat + self.document_tax_1,
            vat + self.document_tax_1,
            vat + self.document_tax_1,  # its own tax, not changed
        ])

        invoice.apply_document_tax(self.document_tax_2.id)
        invoice.invoice_line_ids[0].tax_ids = vat
        invoice.invoice_line_ids.create({'move_id': invoice.id, 'product_id': self.product_a.id})
        self.assert_lines_taxes(invoice, [
            vat,
            vat + self.document_tax_2,
            vat + self.document_tax_2,
            vat + self.document_tax_1,
            vat + self.document_tax_2,
        ])

    def test_tax_outside_domain(self):
        invoice = self._create_document([self.tax_sale_a])
        with self.assertRaisesRegex(UserError, "can't be applied on all the lines"):
            invoice.apply_document_tax(self.tax_sale_b.id)

    def test_no_opt_in(self):
        bill = self._create_invoice(
            move_type='in_invoice',
            invoice_line_ids=[self._prepare_invoice_line(price_unit=100.0, tax_ids=self.tax_purchase_a)],
        )
        self.assertFalse(bill.document_tax_domain)
        with self.assertRaisesRegex(UserError, "only be applied on all the lines of a draft document"):
            bill.apply_document_tax(self.document_tax_1.id)
