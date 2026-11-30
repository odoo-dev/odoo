# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nKrWithholding(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('kr')
    def setUpClass(cls):
        super().setUpClass()
        cls.chart_template = cls.env['account.chart.template']
        cls.product_service = cls._create_product(
            name="Freelance service",
            supplier_taxes_id=cls.chart_template.ref('l10n_kr_Purchase_10'),
        )

    def _create_freelancer_bill(self, fiscal_position_xmlid):
        return self._create_invoice(
            move_type='in_invoice',
            invoice_date='2026-01-15',
            fiscal_position_id=self.chart_template.ref(fiscal_position_xmlid).id,
            invoice_line_ids=[self._prepare_invoice_line(price_unit=1000000.0, product_id=self.product_service)],
            post=True,
        )

    def test_business_income_withholding(self):
        bill = self._create_freelancer_bill('l10n_kr_wht_business')

        # The fiscal position replaces the VAT with the withholding group, withheld only when paying.
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.chart_template.ref('l10n_kr_wht_business_33'))
        self.assertRecordValues(bill, [{'amount_untaxed': 1000000.0, 'amount_tax': 0.0, 'amount_total': 1000000.0}])

    def test_other_income_services_withholding(self):
        bill = self._create_freelancer_bill('l10n_kr_wht_other')

        self.assertEqual(bill.invoice_line_ids.tax_ids, self.chart_template.ref('l10n_kr_wht_service_88'))
        self.assertRecordValues(bill, [{'amount_untaxed': 1000000.0, 'amount_tax': 0.0, 'amount_total': 1000000.0}])

    def test_proxy_vat_payment(self):
        tax_rc = self.chart_template.ref('l10n_kr_Purchase_10_rc')
        tax_rc.active = True
        bill = self._create_invoice(
            move_type='in_invoice',
            invoice_date='2026-01-15',
            invoice_line_ids=[self._prepare_invoice_line(price_unit=1000.0, tax_ids=tax_rc)],
            post=True,
        )

        # The 10% VAT is added to the cost and owed to the tax office; the supplier is paid the net amount only.
        self.assertRecordValues(bill, [{'amount_total': 1000.0}])
        self.assertRecordValues(bill.line_ids.filtered(lambda l: l.display_type == 'tax').sorted('balance'), [
            {'account_id': self.chart_template.ref('l10n_kr_210940').id, 'balance': -100.0},
            {'account_id': bill.invoice_line_ids.account_id.id, 'balance': 100.0},
        ])
