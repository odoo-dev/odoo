from odoo import models

from odoo.addons.account.models.chart_template import template

_LEGAL_NOTES = {
    'l10n_xk_tax_0_E_27_sale': {
        'en': 'VAT exempt under Article 27 of the Law on VAT.',
        'sq': 'Furnizim i liruar nga TVSH-ja, sipas nenit 27 të Ligjit për TVSH-në.',
        'sr': 'Isporuka oslobođena od PDV-a prema članu 27 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_E_28_sale': {
        'en': 'VAT exempt under Article 28 of the Law on VAT.',
        'sq': 'Furnizim i liruar nga TVSH-ja, sipas nenit 28 të Ligjit për TVSH-në.',
        'sr': 'Isporuka oslobođena od PDV-a prema članu 28 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_D_32_sale': {
        'en': 'VAT exempt under Article 32 of the Law on VAT.',
        'sq': 'Furnizim i liruar nga TVSH-ja, sipas nenit 32 të Ligjit për TVSH-në.',
        'sr': 'Isporuka oslobođena od PDV-a prema članu 32 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_D_33_sale': {
        'en': 'VAT exempt under Article 33 of the Law on VAT.',
        'sq': 'Furnizim i liruar nga TVSH-ja, sipas nenit 33 të Ligjit për TVSH-në.',
        'sr': 'Isporuka oslobođena od PDV-a prema članu 33 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_EX_G_sale': {
        'en': 'VAT exempt under Article 31 of the Law on VAT.',
        'sq': 'Furnizim i liruar nga TVSH-ja, sipas nenit 31 të Ligjit për TVSH-në.',
        'sr': 'Isporuka oslobođena od PDV-a prema članu 31 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_EX_S_sale': {
        'en': 'Place of supply outside Kosovo, Article 20 of the Law on VAT.',
        'sq': 'Vendi i furnizimit jashtë Kosovës, neni 20 i Ligjit për TVSH-në.',
        'sr': 'Mesto isporučivanja van Kosova, član 20 Zakona o PDV-u.',
    },
    'l10n_xk_tax_0_RC_sale': {
        'en': 'Reverse charge: VAT to be paid by the customer, Article 52 of the Law on VAT.',
        'sq': 'Ngarkesë e kundërt: TVSH-në e paguan blerësi, neni 52 i Ligjit për TVSH-në.',
        'sr': 'Suprotno zaduženje: PDV plaća kupac, član 52 Zakona o PDV-u.',
    },
}


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    @template('xk')
    def _get_xk_template_data(self):
        return {
            'code_digits': '6',
        }

    @template('xk', 'account.tax')
    def _get_xk_account_tax(self):
        result = {}
        for xmlid, notes in _LEGAL_NOTES.items():
            note_html = '<p>%s</p>' % notes['en']
            result[xmlid] = {
                'invoice_legal_notes': note_html,
                'invoice_legal_notes@sq': '<p>%s</p>' % notes['sq'],
                'invoice_legal_notes@sr': '<p>%s</p>' % notes['sr'],
            }
        return result

    @template('xk', 'res.company')
    def _get_xk_res_company(self):
        return {
            self.env.company.id: {
                'account_fiscal_country_id': 'base.xk',
                'bank_account_code_prefix': '2502',
                'cash_account_code_prefix': '2501',
                'transfer_account_code_prefix': '2506',
                'account_default_pos_receivable_account_id': 'l10n_xk_account_211100',
                'income_currency_exchange_account_id': 'l10n_xk_account_630300',
                'expense_currency_exchange_account_id': 'l10n_xk_account_740200',
                'account_journal_suspense_account_id': 'l10n_xk_account_250500',
                'account_journal_payment_debit_account_id': 'l10n_xk_account_250400',
                'account_journal_payment_credit_account_id': 'l10n_xk_account_250300',
                'account_journal_early_pay_discount_loss_account_id': 'l10n_xk_account_740300',
                'account_journal_early_pay_discount_gain_account_id': 'l10n_xk_account_630500',
                'default_cash_difference_income_account_id': 'l10n_xk_account_630600',
                'default_cash_difference_expense_account_id': 'l10n_xk_account_740500',
                'transfer_account_id': 'l10n_xk_account_250600',
                'expense_account_id': 'l10n_xk_account_730700',
                'income_account_id': 'l10n_xk_account_600100',
                'receivable_account_id': 'l10n_xk_account_210100',
                'payable_account_id': 'l10n_xk_account_500100',
                'account_stock_valuation_id': 'l10n_xk_account_200600',
                'account_sale_tax_id': 'l10n_xk_tax_18_G_sale',
                'account_purchase_tax_id': 'l10n_xk_tax_18_G_purchase',
                'anglo_saxon_accounting': True,
            },
        }
