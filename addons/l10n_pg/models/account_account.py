# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models
from odoo.exceptions import UserError


class AccountAccount(models.Model):
    _inherit = 'account.account'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_l10n_pg_non_creditable_gst_account(self):
        if companies := self.env['res.company'].sudo().search([('l10n_pg_non_creditable_gst_account_id', 'in', self.ids)]):
            raise UserError(self.env._(
                "You cannot delete the account %(account)s because it is used as the Non-Creditable GST account of %(companies)s. "
                "Change it in the Accounting settings first.",
                account=", ".join((companies.l10n_pg_non_creditable_gst_account_id & self).mapped('display_name')),
                companies=", ".join(companies.mapped('name')),
            ))
