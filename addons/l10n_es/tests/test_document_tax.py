from odoo import Command
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestDocumentTax(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('es')
    def setUpClass(cls):
        super().setUpClass()
        ChartTemplate = cls.env['account.chart.template']
        cls.vat_21 = ChartTemplate.ref('account_tax_template_s_iva21b')
        cls.irpf_7 = ChartTemplate.ref('account_tax_template_s_irpf7')
        cls.irpf_15 = ChartTemplate.ref('account_tax_template_s_irpf15')
        cls.product = cls._create_product(lst_price=100.0, taxes_id=[Command.set(cls.vat_21.ids)])
        cls.partner_a.property_account_position_id = ChartTemplate.ref('fp_irpf15')

    def test_irpf_from_fiscal_position(self):
        invoice = self._create_invoice(invoice_line_ids=[
            self._prepare_invoice_line(product_id=self.product),
            self._prepare_invoice_line(product_id=self.product),
        ])
        self.assertRecordValues(invoice.invoice_line_ids, [{'tax_ids': (self.vat_21 + self.irpf_15).ids}] * 2)
        self.assertEqual(invoice.document_tax_id, self.irpf_15)

        invoice.apply_document_tax(self.irpf_7.id)
        self.assertRecordValues(invoice.invoice_line_ids, [{'tax_ids': (self.vat_21 + self.irpf_7).ids}] * 2)

        # The new lines get the IRPF of the document instead of the one of the fiscal position.
        with Form(invoice) as invoice_form:
            with invoice_form.invoice_line_ids.new() as line_form:
                line_form.product_id = self.product
        self.assertRecordValues(invoice.invoice_line_ids, [{'tax_ids': (self.vat_21 + self.irpf_7).ids}] * 3)

    def test_irpf_on_bills(self):
        bill = self._create_invoice(move_type='in_invoice', invoice_line_ids=[
            self._prepare_invoice_line(price_unit=100.0),
        ])
        irpf_15_purchase = self.env['account.chart.template'].ref('account_tax_template_p_irpf15')
        self.assertEqual((self.irpf_15 + irpf_15_purchase).filtered_domain(bill.document_tax_domain), irpf_15_purchase)
