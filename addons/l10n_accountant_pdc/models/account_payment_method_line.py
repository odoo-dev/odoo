# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class AccountPaymentMethodLine(models.Model):
    _inherit = 'account.payment.method.line'

    l10n_latam_validity_period = fields.Integer(
        string="Validity Period",
        help="How long the check can be presented to the bank after its date. Empty: no control.",
    )
    l10n_latam_validity_period_unit = fields.Selection(
        selection=[('days', 'Days'), ('months', 'Months'), ('years', 'Years')],
        string="Validity Period Unit",
    )
    l10n_latam_reminder_days = fields.Integer(
        string="Reminder Days",
        help="Days before the check date to remind the user. Empty: no reminder.",
    )
