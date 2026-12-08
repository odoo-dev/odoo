from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _l10n_gcc_invoice_is_simplified(self):
        # EXTENDS 'l10n_gcc_invoice'
        # Oman allows a Simplified Tax Invoice when the supplies, excluding tax, are below
        # OMR 500 (Decision No. 456/2022, article 146). Debit notes keep the Tax Invoice title.
        if self.company_id.country_code == 'OM':
            return (
                not ('debit_origin_id' in self._fields and self.debit_origin_id)
                and self.company_currency_id.compare_amounts(self.amount_untaxed_signed, 500) < 0
            )
        # l10n_om does not depend on l10n_gcc_invoice, which may thus be loaded above or below.
        parent = getattr(super(), '_l10n_gcc_invoice_is_simplified', None)
        return parent() if parent else False
