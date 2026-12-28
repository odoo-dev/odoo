# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class L10n_LatamCheck(models.Model):
    _inherit = 'l10n_latam.check'

    expiry_date = fields.Date(
        compute='_compute_expiry_date',
        store=True,
        help="Last day the check can be presented to the bank.",
    )
    reminder_date = fields.Date(compute='_compute_reminder_date', store=True)
    l10n_pdc_state = fields.Selection(
        selection=[
            ('received', "Received"),
            ('deposited', "Deposited"),
            ('cleared', "Cleared"),
            ('bounced', "Bounced"),
            ('endorsed', "Endorsed"),
            ('returned', "Returned"),
        ],
        string="Status",
        compute='_compute_l10n_pdc_state',
        store=True,
        help="Where the check is now, computed from its journal and last operation.",
    )
    l10n_pdc_line_ids = fields.One2many('account.move.line', 'l10n_pdc_check_id')
    l10n_pdc_bounce_reason_id = fields.Many2one(
        'l10n_pdc.bounce.reason',
        string="Bounce Reason",
        help="Reason given by the bank when the check was returned.",
    )
    l10n_pdc_bounce_date = fields.Date(string="Bounce Date")
    l10n_pdc_bounce_note = fields.Text(string="Bounce Note")
    l10n_pdc_bank_statements_source = fields.Selection(related='original_journal_id.bank_statements_source')

    @api.depends(
        'payment_date',
        'payment_method_line_id.l10n_latam_validity_period',
        'payment_method_line_id.l10n_latam_validity_period_unit',
    )
    def _compute_expiry_date(self):
        self.expiry_date = False
        for check in self.filtered(lambda check: (
            check.payment_date
            and check.payment_method_line_id.l10n_latam_validity_period
            and check.payment_method_line_id.l10n_latam_validity_period_unit
        )):
            method_line = check.payment_method_line_id
            check.expiry_date = fields.Date.add(
                check.payment_date,
                **{method_line.l10n_latam_validity_period_unit: method_line.l10n_latam_validity_period},
            )

    @api.depends('payment_date', 'payment_method_line_id.l10n_latam_reminder_days')
    def _compute_reminder_date(self):
        self.reminder_date = False
        for check in self.filtered(lambda check: (
            check.payment_date and check.payment_method_line_id.l10n_latam_reminder_days
        )):
            check.reminder_date = fields.Date.subtract(
                check.payment_date, days=check.payment_method_line_id.l10n_latam_reminder_days,
            )

    @api.depends(
        'payment_method_line_id',
        'payment_id.state',
        'payment_id.partner_id',
        'current_journal_id.type',
        'current_journal_id.l10n_pdc_is_rejected_check_journal',
        'operation_ids.state',
        'operation_ids.partner_id',
        'l10n_pdc_line_ids.reconciled',
    )
    def _compute_l10n_pdc_state(self):
        self.l10n_pdc_state = False
        for check in self.filtered(lambda check: (
            check.payment_method_line_id.code == 'new_third_party_checks'
            and check.payment_id.state not in ('draft', 'canceled')
        )):
            journal = check.current_journal_id
            last_operation = check._get_last_operation()
            if journal.l10n_pdc_is_rejected_check_journal:
                check.l10n_pdc_state = 'bounced'
            elif journal.type == 'cash':
                check.l10n_pdc_state = 'received'
            elif journal:
                check.l10n_pdc_state = 'cleared' if check._l10n_pdc_is_cleared(last_operation) else 'deposited'
            elif last_operation.partner_id.commercial_partner_id == check.partner_id.commercial_partner_id:
                check.l10n_pdc_state = 'returned'
            else:
                check.l10n_pdc_state = 'endorsed'

    def _l10n_pdc_is_cleared(self, deposit):
        self.ensure_one()
        line = self.l10n_pdc_line_ids.filtered(lambda line: line.move_id == deposit.move_id)
        if line:
            return line.reconciled
        # No line of its own (several checks on one line in older data, or no journal entry): follow the deposit payment
        return deposit.state == 'reconciled'

    def action_l10n_pdc_deposit(self):
        self.ensure_one()
        bank_journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'bank'),
        ], limit=1)
        return self.env['l10n_latam.payment.mass.transfer']._get_records_action(
            name=self.env._("Check Transfer"),
            target='new',
            context={
                'active_model': 'l10n_latam.check',
                'active_ids': self.ids,
                'default_to_journal_id': bank_journal.id,
            },
        )

    def action_l10n_pdc_bounce(self):
        self.ensure_one()
        return self.env['l10n_pdc.bounce.wizard']._get_records_action(
            name=self.env._("Bounce Check"),
            target='new',
            context={'default_check_id': self.id},
        )

    def action_l10n_pdc_mark_as_cleared(self):
        self.ensure_one()
        return self.env['l10n_pdc.clear.wizard']._get_records_action(
            name=self.env._("Mark as Cleared"),
            target='new',
            context={'default_check_id': self.id},
        )

    def action_l10n_pdc_return_to_customer(self):
        self.ensure_one()
        journal = self.current_journal_id
        method_line = journal.outbound_payment_method_line_ids.filtered(
            lambda line: line.code == 'out_third_party_checks')[:1]
        if not method_line:
            raise UserError(self.env._(
                "The journal %s needs the outgoing payment method \"Existing Third Party Checks\".",
                journal.display_name,
            ))
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'customer',
            'partner_id': self.partner_id.id,
            'journal_id': journal.id,
            'payment_method_line_id': method_line.id,
            'l10n_latam_move_check_ids': [Command.set(self.ids)],
        })
        payment.action_post()
        return payment._get_records_action(name=self.env._("Return to Customer"))
