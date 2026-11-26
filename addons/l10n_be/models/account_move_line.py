from odoo import _, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _get_tax_deductibility_sources(self):
        # In Belgium, a purchase receipt is not a valid invoice: the VAT it contains can't be deducted.
        if self.move_id.move_type == 'in_receipt' and self.move_id.company_id.account_fiscal_country_id.code == 'BE':
            return [{'label': _("Receipt (not a valid invoice)"), 'rate': 0.0}]
        return super()._get_tax_deductibility_sources()
