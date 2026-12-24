from odoo import api, models


class AccountPaymentMethod(models.Model):
    _inherit = 'account.payment.method'

    @api.model
    def _get_payment_method_information(self):
        res = super()._get_payment_method_information()
        res['online_pay'] = {
            'mode': 'multi',
            'type': ('bank',),
            'country_id': self.env.ref("base.in").id,
        }
        return res
