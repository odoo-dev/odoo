from odoo import Command
from odoo.tests import tagged

from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestTcs(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ChartTemplate = cls.env['account.chart.template']
        cls.tcs_overseas_tour = ChartTemplate.ref('tcs_2_us_394_1_8_overseas')
        cls.tcs_scrap = ChartTemplate.ref('tcs_1_us_394_1_4_scrap')
        cls.product_scrap = cls._create_product(
            name="Scrap",
            lst_price=100.0,
            l10n_in_hsn_code="720449",
            taxes_id=[Command.set((cls.sgst_sale_18 + cls.tcs_scrap).ids)],
        )

    def _create_tcs_invoice(self, products, taxes_per_line):
        return self._create_invoice(
            partner_id=self.partner_a,
            invoice_line_ids=[
                self._prepare_invoice_line(product_id=product, price_unit=100.0, tax_ids=taxes)
                for product, taxes in zip(products, taxes_per_line)
            ],
        )

    def test_apply_tcs_on_gst_inclusive_amount(self):
        gst = self.sgst_sale_18
        invoice = self._create_tcs_invoice([self.product_a] * 2, [gst] * 2)

        invoice.apply_document_tax(self.tcs_overseas_tour.id)
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'tax_ids': (gst + self.tcs_overseas_tour).ids},
            {'tax_ids': (gst + self.tcs_overseas_tour).ids},
        ])
        # TCS is collected on the amount including GST: 2 * 2% * (100 + 18)
        self.assertRecordValues(invoice.line_ids.filtered(lambda line: line.tax_line_id == self.tcs_overseas_tour), [
            {'balance': -4.72},
        ])
        self.assertRecordValues(invoice, [{'amount_total': 240.72}])

    def test_item_tcs_kept(self):
        gst = self.sgst_sale_18
        invoice = self._create_tcs_invoice([self.product_scrap, self.product_a], [gst + self.tcs_scrap, gst])

        invoice.apply_document_tax(self.tcs_overseas_tour.id)
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'tax_ids': (gst + self.tcs_scrap).ids},
            {'tax_ids': (gst + self.tcs_overseas_tour).ids},
        ])

    def test_tcs_not_proposed(self):
        invoice = self._create_tcs_invoice([self.product_a], [self.sgst_sale_18])
        self.assertTrue(invoice.document_tax_domain)

        bill = self._create_invoice(
            move_type='in_invoice',
            partner_id=self.partner_a,
            invoice_line_ids=[self._prepare_invoice_line(product_id=self.product_a, tax_ids=self.sgst_purchase_5)],
        )
        self.assertFalse(bill.document_tax_domain)

        self.default_company.l10n_in_tcs_feature = False
        invoice.invalidate_recordset(['document_tax_domain'])
        self.assertFalse(invoice.document_tax_domain)
