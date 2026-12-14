from odoo import models

# Uzbek VAT rate of the e-invoice, keyed by tax group template xmlid.
L10N_UZ_EDI_TAX_GROUP_VAT_RATES = {
    'l10n_uz_tax_group_12': 'standard',
    'l10n_uz_tax_group_zero_rated': 'zero',
    'l10n_uz_tax_group_exempt': 'exempt',
}


class AccountTax(models.Model):
    _inherit = 'account.tax'

    def _l10n_uz_edi_get_vat_rate(self):
        """ Return the Uzbek VAT rate of the tax: 'standard', 'zero', 'exempt' or False when the tax is not a VAT. """
        self.ensure_one()
        ChartTemplate = self.env['account.chart.template'].with_company(self.company_id)
        for xmlid, vat_rate in L10N_UZ_EDI_TAX_GROUP_VAT_RATES.items():
            tax_group = ChartTemplate.ref(xmlid, raise_if_not_found=False)
            if tax_group and self.tax_group_id == tax_group:
                return vat_rate
        return False
