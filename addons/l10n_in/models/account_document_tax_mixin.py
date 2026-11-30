from odoo import models


class AccountDocumentTaxMixin(models.AbstractModel):
    _inherit = 'account.document.tax.mixin'

    def _get_document_tax_domain(self):
        # TCS taxes are collected on (most of) the lines of the sale documents.
        if self.company_id.l10n_in_tcs_feature and self._get_document_tax_type_tax_use() == 'sale':
            return [('l10n_in_tax_type', '=', 'tcs'), ('type_tax_use', '=', 'sale')]
        return super()._get_document_tax_domain()
