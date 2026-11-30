from odoo import models


class AccountDocumentTaxMixin(models.AbstractModel):
    _inherit = 'account.document.tax.mixin'

    def _get_document_tax_domain(self):
        # The withholding (ritenuta d'acconto) is applied on (most of) the lines of the documents of professionals.
        # ENASARCO is excluded as it is a pension fund, applied along with the withholding.
        if self.company_id.account_fiscal_country_id.code == 'IT':
            return [
                ('l10n_it_withholding_type', 'in', ('RT01', 'RT02')),
                ('type_tax_use', '=', self._get_document_tax_type_tax_use()),
            ]
        return super()._get_document_tax_domain()
