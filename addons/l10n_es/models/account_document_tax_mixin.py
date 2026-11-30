from odoo import models


class AccountDocumentTaxMixin(models.AbstractModel):
    _inherit = 'account.document.tax.mixin'

    def _get_document_tax_domain(self):
        # The IRPF withholding is applied on (most of) the lines of the documents of professionals.
        if self.company_id.account_fiscal_country_id.code == 'ES':
            return [('l10n_es_type', '=', 'retencion'), ('type_tax_use', '=', self._get_document_tax_type_tax_use())]
        return super()._get_document_tax_domain()
