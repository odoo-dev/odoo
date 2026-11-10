# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pg_non_creditable_gst_account_id = fields.Many2one(
        comodel_name='account.account',
        string="Non-Creditable GST Account",
        check_company=True,
        ondelete='restrict',
        help="Share of GST on costs shared between taxable and exempt sales that cannot be claimed (Form G1 Note 5).",
    )
