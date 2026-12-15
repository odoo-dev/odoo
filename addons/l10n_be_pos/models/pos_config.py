# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model_create_multi
    def create(self, vals_list):
        company_ids = {vals['company_id'] for vals in vals_list if vals.get('company_id')}
        if be_companies := self.env['res.company'].browse(company_ids).exists().filtered(
            lambda company: company.country_id.code == 'BE',
        ):
            rounding_by_company = {}
            for rounding in self.env['account.cash.rounding'].with_context(lang='en_US').search([
                ('company_id', 'in', be_companies.ids),
                ('name', '=', 'Round to 0.05'),
            ]):
                rounding_by_company.setdefault(rounding.company_id.id, rounding)
            for vals in vals_list:
                if rounding_method := rounding_by_company.get(vals.get('company_id')):
                    vals['cash_rounding'] = True
                    vals['rounding_method'] = rounding_method.id
                    vals['only_round_cash_method'] = True
        return super().create(vals_list)
