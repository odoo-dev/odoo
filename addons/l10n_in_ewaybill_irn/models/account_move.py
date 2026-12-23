# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def button_request_cancel(self):
        """ The e-waybill must be cancelled before the e-invoice cancellation is sent. """
        self._l10n_in_ewaybill_check_cancelled()
        return super().button_request_cancel()
