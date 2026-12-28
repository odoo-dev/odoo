# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class L10nPdcClearWizard(models.TransientModel):
    _name = 'l10n_pdc.clear.wizard'
    _description = "Mark Check as Cleared"

    check_id = fields.Many2one('l10n_latam.check', required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)

    def action_confirm(self):
        self.ensure_one()
        check = self.check_id
        if check.issue_state != 'handed':
            return

        # Same result as importing the bank statement line and reconciling it with the check
        journal = check.original_journal_id
        statement_line_vals = {
            'journal_id': journal.id,
            'date': self.date,
            'amount': -check.amount,
            'partner_id': check.partner_id.id,
            'payment_ref': self.env._("Check %s", check.name),
            'counterpart_account_id': check.outstanding_line_id.account_id.id,
        }
        # The check is in another currency than the bank: the bank debits its value in the journal currency
        if check.currency_id != (journal.currency_id or journal.company_id.currency_id):
            statement_line_vals.update({
                'amount': check.outstanding_line_id.balance,
                'foreign_currency_id': check.currency_id.id,
                'amount_currency': -check.amount,
            })
        statement_line = self.env['account.bank.statement.line'].create(statement_line_vals)
        counterpart_line = statement_line._seek_for_lines()[2]
        (counterpart_line + check.outstanding_line_id).reconcile()
