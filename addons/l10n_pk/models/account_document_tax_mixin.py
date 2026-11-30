from odoo import models


class AccountDocumentTaxMixin(models.AbstractModel):
    _inherit = 'account.document.tax.mixin'

    def _get_document_tax_domain(self):
        # The further tax is applied on (most of) the lines of the sales to unregistered customers.
        if self.company_id.account_fiscal_country_id.code == 'PK' and self._get_document_tax_type_tax_use() == 'sale':
            return [('l10n_pk_is_further_tax', '=', True), ('type_tax_use', '=', 'sale')]
        return super()._get_document_tax_domain()
