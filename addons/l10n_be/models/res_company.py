from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _get_default_vat_disabled_tax(self):
        self.ensure_one()
        if self.account_fiscal_country_id.code != 'BE':
            return super()._get_default_vat_disabled_tax()
        return self._get_or_create_chart_template_record('account.tax', 'attn_VAT-OUT-00-NA-S', {})

    def _get_tax_deduction_prorata_regularization_tags(self, tax_rep, balance):
        # Grid 61: regularizations in favor of the State (less deducted), grid 62: in favor of the company.
        if self.account_fiscal_country_id.code != 'BE':
            return super()._get_tax_deduction_prorata_regularization_tags(tax_rep, balance)
        return self.env['account.account.tag']._get_tax_tags('62' if balance > 0 else '61', self.account_fiscal_country_id.id)

    def _inverse_vat_disabled(self):
        super()._inverse_vat_disabled()
        for company in self.filtered(lambda c: c.vat_disabled_available and c.account_fiscal_country_id.code == 'BE' and c.chart_template):
            ChartTemplate = company.env['account.chart.template'].with_company(company)
            chart_template_data = ChartTemplate._get_chart_template_data(company.chart_template)

            no_subject_to_vat_fp = company._get_or_create_chart_template_record('account.fiscal.position', 'fiscal_position_template_7', chart_template_data)
            fps_to_toggle = self.env['account.fiscal.position'].with_context(active_test=False).search([
                ('company_id', '=', company.id),
                *([('id', '!=', no_subject_to_vat_fp.id)] if no_subject_to_vat_fp else []),
            ])
            fps_to_toggle.active = not company.vat_disabled
            if no_subject_to_vat_fp:
                no_subject_to_vat_fp.active = company.vat_disabled
                no_subject_to_vat_fp.tax_ids.active = company.vat_disabled
