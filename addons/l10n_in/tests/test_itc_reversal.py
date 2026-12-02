from odoo import Command
from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon
from odoo.exceptions import UserError
from odoo.tests import Form, tagged


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestItcReversal(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ChartTemplate = cls.env['account.chart.template']
        cls.gst_purchase_18 = ChartTemplate.ref('sgst_purchase_18')
        cls.igst_purchase_18 = ChartTemplate.ref('igst_purchase_18')
        cls.tag_non_itc = cls.env.ref('l10n_in.tax_tag_non_itc')
        cls.tag_other_non_itc = cls.env.ref('l10n_in.tax_tag_other_non_itc')
        cls.tag_cgst = cls.env.ref('l10n_in.tax_tag_cgst')
        cls.tag_sgst = cls.env.ref('l10n_in.tax_tag_sgst')
        cls.tag_igst = cls.env.ref('l10n_in.tax_tag_igst')

    def _create_reversal(self, bill):
        action = bill.action_l10n_in_reverse_itc()
        return self.env['account.move'].browse(action['res_id'])

    def _set_percentages(self, reversal, percentage_by_line):
        reversal.write({'l10n_in_itc_invoice_line_ids': [
            Command.update(line.id, {'l10n_in_itc_deductible_percentage': percentage})
            for line, percentage in percentage_by_line.items()
        ]})

    def _sum_by_tags(self, move, *tags):
        return sum(move.line_ids.filtered(lambda line: all(tag in line.tax_tag_ids for tag in tags)).mapped('balance'))

    def test_itc_reversal_full_then_partial(self):
        bill = self.init_invoice('in_invoice', partner=self.partner_a, amounts=[1000.0, 500.0], taxes=self.gst_purchase_18, post=True)
        self.assertEqual(set(bill.invoice_line_ids.mapped('l10n_in_itc_deductible_percentage')), {1.0})

        reversal = self._create_reversal(bill)
        self.assertEqual(reversal.move_type, 'entry')
        self.assertEqual(reversal.state, 'draft')
        self.assertEqual(reversal.l10n_in_itc_origin_move_id, bill)
        self.assertEqual(bill.l10n_in_itc_reversal_move_ids, reversal)
        self.assertEqual(reversal.l10n_in_itc_invoice_line_ids, bill.invoice_line_ids)
        self.assertEqual(reversal.l10n_in_itc_reversal_reason, 'blocked')
        # By default, the whole credit is reversed.
        self.assertEqual(set(bill.invoice_line_ids.mapped('l10n_in_itc_deductible_percentage')), {0.0})

        # 1500 * 9% = 135 per head: one credit per input tax account, one tagged debit per head.
        bill_tax_lines = bill.line_ids.filtered('tax_line_id')
        tax_lines = reversal.line_ids.filtered(lambda line: not line.tax_tag_ids)
        counterpart_lines = reversal.line_ids.filtered('tax_tag_ids')
        self.assertEqual(len(tax_lines), 2)
        self.assertEqual(len(counterpart_lines), 2)
        self.assertEqual(tax_lines.account_id, bill_tax_lines.account_id)
        self.assertEqual(sum(tax_lines.mapped('balance')), -270.0)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc, self.tag_cgst), 135.0)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc, self.tag_sgst), 135.0)

        # The user changes the counterpart account: it must survive a recomputation.
        other_account = self.company_data['default_account_expense'].copy({'code': 'ITCREV'})
        counterpart_lines.account_id = other_account

        # First line 50% deductible, second line fully deductible: 1000 * 9% * 50% = 45 per head.
        first, second = bill.invoice_line_ids.sorted(lambda line: -line.price_subtotal)
        self._set_percentages(reversal, {first: 0.5, second: 1.0})
        self.assertEqual(first.l10n_in_itc_deductible_percentage, 0.5)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc, self.tag_cgst), 45.0)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc, self.tag_sgst), 45.0)
        self.assertEqual(sum(reversal.line_ids.filtered(lambda line: not line.tax_tag_ids).mapped('balance')), -90.0)
        self.assertEqual(reversal.line_ids.filtered('tax_tag_ids').account_id, other_account)

        # Everything deductible: nothing to reverse anymore.
        self._set_percentages(reversal, {first: 1.0})
        self.assertFalse(reversal.line_ids)

        self._set_percentages(reversal, {first: 0.0})
        reversal.action_post()
        self.assertEqual(reversal.state, 'posted')
        self.assertEqual(sum(reversal.line_ids.mapped('debit')), 180.0)

        # Only one reversal per bill.
        with self.assertRaises(UserError):
            bill.action_l10n_in_reverse_itc()

    def test_itc_reversal_other_section(self):
        bill = self.init_invoice('in_invoice', partner=self.partner_b, amounts=[1000.0], taxes=self.igst_purchase_18, post=True)
        reversal = self._create_reversal(bill)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc, self.tag_igst), 180.0)

        reversal.l10n_in_itc_reversal_reason = 'others'
        self.assertEqual(self._sum_by_tags(reversal, self.tag_non_itc), 0.0)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_other_non_itc, self.tag_igst), 180.0)

        # The section is kept when the amounts are recomputed.
        self._set_percentages(reversal, {bill.invoice_line_ids: 0.5})
        self.assertEqual(reversal.l10n_in_itc_reversal_reason, 'others')
        self.assertEqual(self._sum_by_tags(reversal, self.tag_other_non_itc, self.tag_igst), 90.0)

    def test_itc_reversal_form(self):
        bill = self.init_invoice('in_invoice', partner=self.partner_a, amounts=[1000.0], taxes=self.gst_purchase_18, post=True)
        reversal = self._create_reversal(bill)
        # The test Form helper cannot edit many2many rows: the percentages are written the way the
        # web client does it (see '_set_percentages'), the section through the form.
        self._set_percentages(reversal, {bill.invoice_line_ids: 0.25})
        with Form(reversal) as reversal_form:
            reversal_form.l10n_in_itc_reversal_reason = 'others'
        self.assertEqual(reversal.l10n_in_itc_reversal_reason, 'others')
        self.assertEqual(self._sum_by_tags(reversal, self.tag_other_non_itc, self.tag_cgst), 67.5)
        self.assertEqual(self._sum_by_tags(reversal, self.tag_other_non_itc, self.tag_sgst), 67.5)
