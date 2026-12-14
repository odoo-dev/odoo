from odoo import api, models
from odoo.exceptions import ValidationError


class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'

    @api.constrains('clearing_label_id', 'clearing_number')
    def _check_clearing_number(self):
        # EXTENDS base
        super()._check_clearing_number()
        for account in self.filtered(lambda b: b.clearing_number and b.clearing_label_id.country_code == 'UZ'):
            if len(account.clearing_number) != 5 or not account.clearing_number.isdigit():
                raise ValidationError(self.env._("The MFO code of an Uzbek bank account must be exactly 5 digits."))
