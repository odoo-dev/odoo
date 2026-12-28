# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class L10nPdcBounceReason(models.Model):
    _name = 'l10n_pdc.bounce.reason'
    _description = "Check Bounce Reason"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('unique(name)', "A bounce reason with this name already exists.")
