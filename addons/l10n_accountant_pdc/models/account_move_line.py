# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    l10n_pdc_check_id = fields.Many2one('l10n_latam.check', string="Check", index='btree_not_null')
