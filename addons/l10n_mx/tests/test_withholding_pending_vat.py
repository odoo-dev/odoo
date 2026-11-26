from odoo import Command
from odoo.tests import tagged

from odoo.addons.l10n_mx.tests.common import TestMxCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestWithholdingPendingVat(TestMxCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ChartTemplate = cls.env['account.chart.template']
        cls.tax_16 = ChartTemplate.ref('tax14')
        cls.tax_wh_4 = ChartTemplate.ref('tax1')
        cls.tax_pending_4 = ChartTemplate.ref('vat_withheld_pending_T')
        cls.fiscal_position_freight = ChartTemplate.ref('account_fiscal_position_freight')
        cls.account_vat_paid = ChartTemplate.ref('cuenta118_01')
        cls.account_vat_pending_freight = ChartTemplate.ref('cuenta119_01_02')
        cls.product_a.supplier_taxes_id = [Command.set(cls.tax_16.ids)]
        cls.partner_mx.property_account_position_id = cls.fiscal_position_freight

    def _balance(self, account):
        return sum(self.env['account.move.line'].search([
            ('account_id', '=', account.id),
            ('parent_state', '=', 'posted'),
        ]).mapped('balance'))

    def test_freight_withholding_reclassifies_vat(self):
        """ The freight position adds the 4% withholding and the reclassification of the withheld VAT: once paid,
        12% of the VAT is creditable and the withheld 4% remains pending until the withholding is paid.
        """
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_mx.id,
            'invoice_date': '2026-01-01',
            'invoice_line_ids': [Command.create({'product_id': self.product_a.id, 'price_unit': 1000.0})],
        })
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.tax_16 + self.tax_wh_4 + self.tax_pending_4)
        # The reclassification doesn't change the total: 1000 + 160 - 40.
        self.assertAlmostEqual(bill.amount_total, 1120.0)
        bill.action_post()

        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
            'payment_date': '2026-01-15',
        })._create_payments()
        self.assertAlmostEqual(self._balance(self.account_vat_paid), 120.0)
        self.assertAlmostEqual(self._balance(self.account_vat_pending_freight), 40.0)
