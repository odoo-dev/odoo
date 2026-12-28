# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def _prepare_move_liquidity_lines(self, default_vals):
        # EXTENDS l10n_latam_check: the parent only links own checks, this links third party checks too
        liquidity_vals = super()._prepare_move_liquidity_lines(default_vals)
        checks = self.l10n_latam_new_check_ids | self.l10n_latam_move_check_ids
        if checks and len(checks) == len(liquidity_vals):
            for vals, check in zip(liquidity_vals, checks):
                vals['l10n_pdc_check_id'] = check.id
        return liquidity_vals
