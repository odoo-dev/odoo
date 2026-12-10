# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _get_reinvoice_origin(self):
        # The purchase order is what the user started from: name it instead of its vendor bill.
        return self.purchase_line_id.order_id or super()._get_reinvoice_origin()
