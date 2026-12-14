from odoo import models

# Turnover-tax taxes share the zero-rated tax group but are not VAT, so they are recognised by their chart template
# xmlid. A turnover tax created or duplicated by the user has no such xmlid and is treated as zero-rated VAT.
L10N_UZ_EDI_NO_VAT_TAXES = (
    'l10n_uz_tax_sale_turnover_esf',
    'l10n_uz_tax_sale_turnover_kkm',
    'l10n_uz_tax_sale_turnover_marketplace',
    'l10n_uz_tax_sale_turnover_other',
    'l10n_uz_tax_turnover_deemed_sale',
)
# Uzbek VAT rate of the e-invoice, keyed by tax group template xmlid.
L10N_UZ_EDI_TAX_GROUP_VAT_RATES = {
    'l10n_uz_tax_group_12': 'standard',
    'l10n_uz_tax_group_6': 'reduced',
    'l10n_uz_tax_group_zero_rated': 'zero',
    'l10n_uz_tax_group_exempt': 'exempt',
}


class AccountTax(models.Model):
    _inherit = 'account.tax'

    def _l10n_uz_edi_get_vat_rate(self):
        """ Return the Uzbek VAT rate of the tax: 'standard', 'reduced', 'zero', 'exempt', 'no_vat' for turnover
        taxes, or False when the tax is not an Uzbek tax. """
        self.ensure_one()
        ChartTemplate = self.env['account.chart.template'].with_company(self.company_id)
        for xmlid in L10N_UZ_EDI_NO_VAT_TAXES:
            tax = ChartTemplate.ref(xmlid, raise_if_not_found=False)
            if tax and self == tax:
                return 'no_vat'
        for xmlid, vat_rate in L10N_UZ_EDI_TAX_GROUP_VAT_RATES.items():
            tax_group = ChartTemplate.ref(xmlid, raise_if_not_found=False)
            if tax_group and self.tax_group_id == tax_group:
                return vat_rate
        return False
