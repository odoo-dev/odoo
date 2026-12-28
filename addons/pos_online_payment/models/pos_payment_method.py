# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    online_payment_provider_ids = fields.Many2many('payment.provider', string="Allowed Providers", domain="[('is_published', '=', True)]")
    has_an_online_payment_provider = fields.Boolean(compute='_compute_has_an_online_payment_provider', readonly=True)
    type = fields.Selection(
        selection_add=[('online', 'Online')],
        ondelete={"online": "cascade"},
    )

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)

        for record in read_records:
            if record['type'] != 'online':
                continue

            pm = self.env['pos.payment.method'].browse(record['id']).exists()
            providers = pm._get_online_payment_providers().mapped('code') if pm else []
            record['_customer_required'] = bool(set(providers) & set(self._get_customer_required_providers_code()))
        return read_records

    def _get_online_payment_providers(self, pos_config_id=False, error_if_invalid=True):
        self.ensure_one()
        providers_sudo = self.sudo().online_payment_provider_ids
        if not providers_sudo:  # Empty = all published providers
            providers_sudo = self.sudo().env['payment.provider'].search([('is_published', '=', True)])

        if not pos_config_id:
            return providers_sudo

        config_currency = self.sudo().env['pos.config'].browse(pos_config_id).currency_id
        valid_providers = providers_sudo.filtered(lambda p: not p.journal_id.currency_id or p.journal_id.currency_id == config_currency)
        if error_if_invalid and len(providers_sudo) != len(valid_providers):
            raise ValidationError(_("All payment providers configured for an online payment method must use the same currency as the Sales Journal, or the company currency if that is not set, of the POS config."))
        return valid_providers

    @api.depends('type', 'online_payment_provider_ids')
    def _compute_has_an_online_payment_provider(self):
        for pm in self:
            if pm.type == 'online':
                pm.has_an_online_payment_provider = bool(pm._get_online_payment_providers())
            else:
                pm.has_an_online_payment_provider = False

    @api.constrains('config_ids', 'type')
    def _check_pos_config_online_payment(self):
        """ Check that each POS config has at most one online payment method,"""
        for pm in self.filtered(lambda p: p.type == 'online'):
            for config in pm.config_ids:
                other_online_pms = config.payment_method_ids.filtered(lambda other_pm: other_pm.type == 'online' and other_pm.id != pm.id)
                if other_online_pms:
                    raise ValidationError(_("The %s already has one online payment.", config.name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('type', '') == 'online':
                self._force_online_payment_values(vals)
        return super().create(vals_list)

    def write(self, vals):
        if 'type' in vals and vals['type'] == 'online':
            self._force_online_payment_values(vals)
            return super().write(vals)

        opm = self.filtered(lambda p: p.type == 'online')
        not_opm = self - opm

        res = True
        if opm:
            forced_vals = vals.copy()
            self._force_online_payment_values(forced_vals, True)
            res = super(PosPaymentMethod, opm).write(forced_vals) and res
        if not_opm:
            res = super(PosPaymentMethod, not_opm).write(vals) and res

        return res

    @staticmethod
    def _force_online_payment_values(vals, if_present=False):
        if 'type' in vals:
            vals['type'] = 'online'

        disabled_fields_name = ('receivable_account_id', 'outstanding_account_id', 'journal_id', 'payment_provider', 'qr_code_method')
        if if_present:
            for name in disabled_fields_name:
                if name in vals:
                    vals[name] = False
            if 'payment_method_type' in vals:
                vals['payment_method_type'] = 'none'
        else:
            for name in disabled_fields_name:
                vals[name] = False
            vals['payment_method_type'] = 'none'

    def _get_provider_selection(self):
        if len(self) == 1 and self.type == 'online':
            return []
        return super()._get_provider_selection()

    @api.model
    def _get_or_create_online_payment_method(self, company_id, pos_config_id):
        """ Get the first online payment method compatible with the provided pos.config.
            If there isn't any, try to find an existing one in the same company and return it without adding the pos.config to it.
            If there is not, create a new one for the company and return it without adding the pos.config to it.
        """
        # Parameters are ids instead of a pos.config record because this method can be called from a web controller or internally
        payment_method_id = self.env['pos.payment.method'].search([('type', '=', 'online'), ('company_id', '=', company_id), ('config_ids', 'in', pos_config_id)], limit=1).exists()
        if not payment_method_id:
            payment_method_id = self.env['pos.payment.method'].search([('type', '=', 'online'), ('company_id', '=', company_id)], limit=1).exists()
            if not payment_method_id:
                payment_method_id = self.env['pos.payment.method'].create({
                    'name': _('Online Payment'),
                    'type': 'online',
                    'company_id': company_id,
                    'sequence': 3,
                })
                if not payment_method_id:
                    raise ValidationError(_(
                        "Could not create an online payment method (company_id=%(company_id)d, pos_config_id=%(pos_config_id)d)",
                        company_id=company_id,
                        pos_config_id=pos_config_id,
                    ))
        return payment_method_id

    @api.onchange('type')
    def _onchange_type(self):
        """Reset method to hide widget `pos_payment_provider_cards` in form view."""
        self.payment_method_type = 'none'

    def _get_customer_required_providers_code(self):
        return ['aps', 'flutterwave']

    def _create_online_payment_line(self, session, account, message, partner):
        """
        An online payment is already on the receivable of the customer who
        paid. It settles the line directly when both share the same account
        and customer. Otherwise a transfer entry moves exactly the amount of
        the payment to the account and customer being settled.
        """
        self.ensure_one()
        payment_ids = self.env.context.get('pos_online_payment_account_payment_ids')
        if payment_ids is None:
            raise UserError(self.env._("Cannot create a POS online payment without an accounting payment."))

        # Nothing is left to reconcile when the payment has no journal entry,
        # was cancelled, deleted or already matched by an accountant.
        payments = self.env['account.payment'].sudo().browse(payment_ids)
        open_lines = {
            payment: payment.move_id.line_ids.filtered(
                lambda line, account=payment.destination_account_id:
                    line.account_id == account and line.parent_state == 'posted' and not line.reconciled,
            )
            for payment in payments
        }
        direct_payments = payments._filter_paying_directly(account, partner)
        payment_lines = self.env['account.move.line'].sudo().union(open_lines[payment] for payment in direct_payments)
        payments -= direct_payments
        if not payments:
            return payment_lines

        transfer_move = self.env['account.move'].sudo().with_context(skip_invoice_sync=True).create({
            'move_type': 'entry',
            'company_id': session.company_id.id,
            'journal_id': session.config_id.closing_journal_id.id,
            'date': fields.Date.context_today(self),
            'ref': message or self.env._(
                "Transfer Online payment %(account_name)s => %(pos_receivable_name)s",
                account_name=payments.destination_account_id.mapped('name'),
                pos_receivable_name=account.name,
            ),
            'line_ids': [
                *(Command.create({
                    'name': self.env._("Online Payment Transfer"),
                    'account_id': payment.destination_account_id.id,
                    'partner_id': payment.partner_id.id,
                    'currency_id': payment.currency_id.id,
                    'amount_currency': payment.amount_signed,
                    'balance': payment.amount_company_currency_signed,
                }) for payment in payments),
                Command.create({
                    'name': self.env._("Online Payment Transfer"),
                    'account_id': account.id,
                    'partner_id': partner.commercial_partner_id.id,
                    'currency_id': payments.currency_id.id,
                    'amount_currency': -sum(payments.mapped('amount_signed')),
                    'balance': -sum(payments.mapped('amount_company_currency_signed')),
                }),
            ],
        })
        transfer_move._post()

        # Lines are created in the same order as the payments
        *customer_lines, transfer_line = transfer_move.line_ids.sorted('id')
        transfer_line._reconcile_plan([
            line + open_lines[payment] for payment, line in zip(payments, customer_lines)
        ])
        return payment_lines + transfer_line

    def _create_payment_line(self, session, amount, account=None, message=None, partner=None, foreign_currency=None, amount_currency=None):
        if self.type == 'online':
            return self._create_online_payment_line(session, account, message, partner)
        return super()._create_payment_line(session, amount, account, message, partner, foreign_currency, amount_currency)
