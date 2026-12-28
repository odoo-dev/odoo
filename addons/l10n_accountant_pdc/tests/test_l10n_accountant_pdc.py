# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.l10n_latam_check.tests.common import L10nLatamCheckTest


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nAccountantPdc(L10nLatamCheckTest):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.setup_other_company(name='company_ar', country_id=cls.env.ref('base.ar').id)['company']
        cash_journals = cls.env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'cash')])
        cls.rejected_journal = cash_journals.filtered('l10n_pdc_is_rejected_check_journal')
        cls.third_party_journal = cash_journals.filtered(
            lambda journal: not journal.l10n_pdc_is_rejected_check_journal
            and 'new_third_party_checks' in journal.inbound_payment_method_line_ids.mapped('code'),
        )
        cls.bank_journal_ar = cls.env['account.journal'].search([
            ('company_id', '=', company.id),
            ('type', '=', 'bank'),
        ], limit=1)

    def _transfer_checks(self, checks, journal):
        self.env['l10n_latam.payment.mass.transfer'].with_context(
            active_model='l10n_latam.check', active_ids=checks.ids,
        ).create({'to_journal_id': journal.id})._create_payments()

    def _send_checks(self, checks, journal, partner):
        payment = self.env['account.payment'].create({
            'partner_id': partner.id,
            'payment_type': 'outbound',
            'journal_id': journal.id,
            'payment_method_line_id': journal.outbound_payment_method_line_ids.filtered(
                lambda line: line.code == 'out_third_party_checks').id,
            'l10n_latam_move_check_ids': [Command.set(checks.ids)],
        })
        payment.action_post()

    def _bounce(self, check, reason):
        self.env['l10n_pdc.bounce.wizard'].create({
            'check_id': check.id,
            'bounce_reason_id': reason.id,
        }).action_confirm()

    def test_third_party_check_flow(self):
        method_line = self.third_party_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == 'new_third_party_checks')
        method_line.write({
            'l10n_latam_validity_period': 6,
            'l10n_latam_validity_period_unit': 'months',
            'l10n_latam_reminder_days': 7,
        })
        receipt = self.env['account.payment'].create({
            'partner_id': self.partner_a.id,
            'payment_type': 'inbound',
            'journal_id': self.third_party_journal.id,
            'payment_method_line_id': method_line.id,
            'l10n_latam_new_check_ids': [
                Command.create({'name': '00000001', 'payment_date': '2027-01-09', 'amount': 100}),
                Command.create({'name': '00000002', 'payment_date': '2027-02-08', 'amount': 100}),
                Command.create({'name': '00000003', 'payment_date': '2027-03-15', 'amount': 50}),
            ],
        })
        receipt.action_post()
        check_1, check_2, check_3 = receipt.l10n_latam_new_check_ids.sorted('name')
        self.assertEqual(check_1.expiry_date, fields.Date.to_date('2027-07-09'))
        self.assertEqual(check_1.reminder_date, fields.Date.to_date('2027-01-02'))
        self.assertEqual(receipt.l10n_latam_new_check_ids.mapped('l10n_pdc_state'), ['received'] * 3)

        self._transfer_checks(check_1 + check_2, self.bank_journal_ar)
        self.assertEqual((check_1 + check_2).mapped('l10n_pdc_state'), ['deposited'] * 2)

        # The bank pays check 1: its line in the deposit gets reconciled
        deposit_line = check_1.l10n_pdc_line_ids.filtered(lambda line: line.journal_id == self.bank_journal_ar)
        bank_move = self.env['account.move'].create({
            'journal_id': self.bank_journal_ar.id,
            'line_ids': [
                Command.create({'account_id': self.bank_journal_ar.default_account_id.id, 'debit': 100}),
                Command.create({'account_id': deposit_line.account_id.id, 'credit': 100}),
            ],
        })
        bank_move.action_post()
        bank_line = bank_move.line_ids.filtered(lambda line: line.account_id == deposit_line.account_id)
        (bank_line + deposit_line).reconcile()
        self.assertEqual(check_1.l10n_pdc_state, 'cleared')
        self.assertEqual(check_2.l10n_pdc_state, 'deposited')

        # Bounce, redeposit, bounce again and return to the customer
        insufficient_funds = self.env.ref('l10n_accountant_pdc.bounce_reason_insufficient_funds')
        signature_mismatch = self.env.ref('l10n_accountant_pdc.bounce_reason_signature_mismatch')
        self._bounce(check_2, insufficient_funds)
        self.assertEqual(check_2.l10n_pdc_state, 'bounced')
        self.assertEqual(check_2.current_journal_id, self.rejected_journal)
        self.assertEqual(check_2.l10n_pdc_bounce_reason_id, insufficient_funds)

        action = check_2.action_l10n_pdc_deposit()
        self.env['l10n_latam.payment.mass.transfer'].with_context(action['context']).create({})._create_payments()
        self.assertEqual(check_2.l10n_pdc_state, 'deposited')
        self.assertEqual(check_2.current_journal_id, self.bank_journal_ar)

        self._bounce(check_2, signature_mismatch)
        self.assertEqual(check_2.l10n_pdc_bounce_reason_id, signature_mismatch)

        check_2.action_l10n_pdc_return_to_customer()
        self.assertEqual(check_2.l10n_pdc_state, 'returned')
        self.assertEqual(check_2.operation_ids.sorted('id')[-1:].partner_id, self.partner_a)

        # An endorsed check bounces: the vendor brings it back
        self._send_checks(check_3, self.third_party_journal, self.partner_b)
        self.assertEqual(check_3.l10n_pdc_state, 'endorsed')
        self._bounce(check_3, insufficient_funds)
        self.assertEqual(check_3.l10n_pdc_state, 'bounced')
        self.assertEqual(check_3.operation_ids.sorted('id')[-1:].partner_id, self.partner_b)

        method_line.write({'l10n_latam_validity_period': 0, 'l10n_latam_reminder_days': 0})
        self.assertFalse(check_1.expiry_date)
        self.assertFalse(check_1.reminder_date)

    def test_own_check_flow(self):
        payment = self.env['account.payment'].create({
            'partner_id': self.partner_b.id,
            'payment_type': 'outbound',
            'journal_id': self.bank_journal_ar.id,
            'payment_method_line_id': self.bank_journal_ar.outbound_payment_method_line_ids.filtered(
                lambda line: line.code == 'own_checks').id,
            'l10n_latam_new_check_ids': [
                Command.create({'name': '00000010', 'payment_date': fields.Date.today(), 'amount': 1000}),
            ],
        })
        payment.action_post()
        check = payment.l10n_latam_new_check_ids
        self.assertEqual(check.issue_state, 'handed')

        # A bounce of our own check is only logged
        self._bounce(check, self.env.ref('l10n_accountant_pdc.bounce_reason_insufficient_funds'))
        self.assertEqual(check.issue_state, 'handed')
        self.assertTrue(check.l10n_pdc_bounce_date)
        self.assertEqual(check.operation_ids, self.env['account.payment'])

        self.env['l10n_pdc.clear.wizard'].create({'check_id': check.id}).action_confirm()
        self.assertEqual(check.issue_state, 'debited')
        statement_line = self.env['account.bank.statement.line'].search([('journal_id', '=', self.bank_journal_ar.id)])
        self.assertRecordValues(statement_line, [{
            'amount': -1000,
            'partner_id': self.partner_b.id,
            'is_reconciled': True,
        }])
