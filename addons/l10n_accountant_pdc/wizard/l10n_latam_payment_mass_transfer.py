# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models
from odoo.exceptions import UserError


class L10n_LatamPaymentMassTransfer(models.TransientModel):
    _inherit = 'l10n_latam.payment.mass.transfer'

    def _create_payments(self):
        outbound_payment = super()._create_payments()
        deposit = self.check_ids[:1]._get_last_operation()
        if self.to_journal_id.type == 'bank' and not deposit.move_id:
            raise UserError(self.env._(
                "Set an Outstanding Receipts account on the incoming payment method of %s to deposit checks.",
                self.to_journal_id.display_name,
            ))
        return outbound_payment
