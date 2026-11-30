from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestDocumentTax(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    def setUpClass(cls):
        super().setUpClass()
        cls.further_tax = cls.env['account.chart.template'].ref('pk_sales_tax_gst_ft_4')

    def test_further_tax(self):
        gst = self.company_data['default_tax_sale']
        invoice = self._create_invoice(invoice_line_ids=[
            self._prepare_invoice_line(price_unit=100.0, tax_ids=gst),
            self._prepare_invoice_line(price_unit=200.0, tax_ids=gst),
        ])
        invoice.apply_document_tax(self.further_tax.id)
        self.assertRecordValues(invoice.invoice_line_ids, [{'tax_ids': (gst + self.further_tax).ids}] * 2)

        bill = self._create_invoice(move_type='in_invoice', invoice_line_ids=[
            self._prepare_invoice_line(price_unit=100.0),
        ])
        self.assertFalse(bill.document_tax_domain)
