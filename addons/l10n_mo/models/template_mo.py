# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models

from odoo.addons.account.models.chart_template import template


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    @template('mo')
    def _get_mo_template_data(self):
        return {
            'code_digits': '6',
        }

    @template('mo', 'res.company')
    def _get_mo_res_company(self):
        return {
            self.env.company.id: {
                'anglo_saxon_accounting': True,
                'account_fiscal_country_id': 'base.mo',
                'bank_account_code_prefix': '11010',
                'cash_account_code_prefix': '11020',
                'transfer_account_code_prefix': '11070',
                'receivable_account_id': 'l10n_mo_120100',
                'payable_account_id': 'l10n_mo_210100',
                'account_default_pos_receivable_account_id': 'l10n_mo_120200',
                'income_account_id': 'l10n_mo_410100',
                'expense_account_id': 'l10n_mo_510100',
                'income_currency_exchange_account_id': 'l10n_mo_460400',
                'expense_currency_exchange_account_id': 'l10n_mo_650400',
                'account_journal_suspense_account_id': 'l10n_mo_110400',
                'transfer_account_id': 'l10n_mo_110700',
                'default_cash_difference_income_account_id': 'l10n_mo_460700',
                'default_cash_difference_expense_account_id': 'l10n_mo_650900',
                'account_journal_early_pay_discount_gain_account_id': 'l10n_mo_460600',
                'account_journal_early_pay_discount_loss_account_id': 'l10n_mo_640400',
                'deferred_expense_account_id': 'l10n_mo_150200',
                'deferred_revenue_account_id': 'l10n_mo_220200',
                'account_stock_valuation_id': 'l10n_mo_140100',
                'account_production_wip_account_id': 'l10n_mo_140400',
            },
        }

    def _get_account_parent_xmlid(self, code_prefix, template_code):
        if template_code == 'mo':
            return {
                '11010': 'l10n_mo_110000',
                '11020': 'l10n_mo_110000',
                '11070': 'l10n_mo_110000',
            }.get(code_prefix)
        return super()._get_account_parent_xmlid(code_prefix, template_code)

    def _get_bank_fees_reco_account(self, company):
        # The return has no line for bank fees: they belong to "Other financial expenses" (Attachment B, VI.3).
        mo_account = self.with_company(company).ref('l10n_mo_640300', raise_if_not_found=False)
        return mo_account or super()._get_bank_fees_reco_account(company)

    @template('mo', 'account.journal')
    def _get_mo_account_journal(self):
        return {
            'bank': {'default_account_id': 'l10n_mo_110100'},
            'cash': {
                'name': self.env._("Cash"),
                'type': 'cash',
                'default_account_id': 'l10n_mo_110200',
            },
        }

    @template('mo', 'account.account')
    def _get_mo_account_account(self):
        return {
            'l10n_mo_140100': {'account_stock_variation_id': 'l10n_mo_510300'},
            'l10n_mo_170200': {'asset_depreciation_account_id': 'l10n_mo_170210', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170300': {'asset_depreciation_account_id': 'l10n_mo_170310', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170400': {'asset_depreciation_account_id': 'l10n_mo_170410', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170500': {'asset_depreciation_account_id': 'l10n_mo_170510', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170600': {'asset_depreciation_account_id': 'l10n_mo_170610', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170700': {'asset_depreciation_account_id': 'l10n_mo_170710', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170800': {'asset_depreciation_account_id': 'l10n_mo_170810', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_170900': {'asset_depreciation_account_id': 'l10n_mo_170910', 'asset_expense_account_id': 'l10n_mo_630100'},
            'l10n_mo_180100': {'asset_depreciation_account_id': 'l10n_mo_180110', 'asset_expense_account_id': 'l10n_mo_630200'},
            'l10n_mo_180200': {'asset_depreciation_account_id': 'l10n_mo_180210', 'asset_expense_account_id': 'l10n_mo_630200'},
        }
