# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date


class L10nPdcBounceWizard(models.TransientModel):
    _name = 'l10n_pdc.bounce.wizard'
    _description = "Bounce Check"

    check_id = fields.Many2one('l10n_latam.check', required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    bounce_reason_id = fields.Many2one('l10n_pdc.bounce.reason', required=True)
    note = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        check = self.check_id
        if check.l10n_pdc_state in ('deposited', 'endorsed'):
            self._move_check_to_rejected_journal()
        # Own checks only log the bounce: the check stays handed until it is voided or cleared
        elif check.issue_state != 'handed':
            return
        check.write({
            'l10n_pdc_bounce_date': self.date,
            'l10n_pdc_bounce_reason_id': self.bounce_reason_id.id,
            'l10n_pdc_bounce_note': self.note,
        })
        check.message_post(body=self.env._(
            "Check bounced on %(date)s. Reason: %(reason)s. %(note)s",
            date=format_date(self.env, self.date),
            reason=self.bounce_reason_id.name,
            note=self.note or '',
        ))

    def _move_check_to_rejected_journal(self):
        check = self.check_id
        rejected_journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(check.company_id),
            ('l10n_pdc_is_rejected_check_journal', '=', True),
        ], limit=1)
        if not rejected_journal:
            raise UserError(self.env._("Enable \"Rejected Checks Journal\" on a cash journal to bounce checks."))
        if check.l10n_pdc_state == 'deposited':
            self.env['l10n_latam.payment.mass.transfer'].with_context(
                active_model='l10n_latam.check', active_ids=check.ids,
            ).create({'to_journal_id': rejected_journal.id, 'payment_date': self.date})._create_payments()
            return
        # The vendor brings the check back: receive it again from them, which reopens their debt
        method_line = rejected_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == 'in_third_party_checks')[:1]
        if not method_line:
            raise UserError(self.env._(
                "The journal %s needs the incoming payment method \"Existing Third Party Checks\".",
                rejected_journal.display_name,
            ))
        payment = self.env['account.payment'].create({
            'partner_id': check._get_last_operation().partner_id.id,
            'partner_type': 'supplier',
            'payment_type': 'inbound',
            'journal_id': rejected_journal.id,
            'payment_method_line_id': method_line.id,
            'date': self.date,
            'l10n_latam_move_check_ids': [Command.set(check.ids)],
        })
        payment.action_post()
