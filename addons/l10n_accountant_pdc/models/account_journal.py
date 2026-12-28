# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import defaultdict

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    l10n_pdc_is_rejected_check_journal = fields.Boolean(
        string="Rejected Checks Journal",
        help="Bounced third party checks are moved to this journal.",
    )

    def _fill_bank_cash_dashboard_data(self, dashboard_data):
        super()._fill_bank_cash_dashboard_data(dashboard_data)
        journals = self.filtered(lambda journal: journal.type in ('bank', 'cash'))
        if not journals:
            return
        received_checks = self._l10n_pdc_get_checks_totals(
            'current_journal_id', [('current_journal_id', 'in', journals.ids), ('l10n_pdc_state', '=', 'received')])
        checks_to_clear = self._l10n_pdc_get_checks_totals(
            'current_journal_id', [('current_journal_id', 'in', journals.ids), ('l10n_pdc_state', '=', 'deposited')])
        handed_checks = self._l10n_pdc_get_checks_totals(
            'original_journal_id', [('original_journal_id', 'in', journals.ids), ('issue_state', '=', 'handed')])
        for journal in journals:
            currency = journal.currency_id or self.env['res.currency'].browse(journal.company_id.sudo().currency_id.id)
            received_amount, received_count = received_checks.get(journal, (0, 0))
            to_clear_amount, to_clear_count = checks_to_clear.get(journal, (0, 0))
            handed_amount, handed_count = handed_checks.get(journal, (0, 0))
            dashboard_data[journal.id].update({
                'l10n_pdc_received_checks_count': received_count,
                'l10n_pdc_received_checks_amount': currency.format(received_amount),
                'l10n_pdc_checks_to_clear_count': to_clear_count,
                'l10n_pdc_checks_to_clear_amount': currency.format(to_clear_amount),
                'l10n_pdc_handed_checks_count': handed_count,
                'l10n_pdc_handed_checks_amount': currency.format(handed_amount),
            })

    def _l10n_pdc_get_checks_totals(self, journal_field, domain):
        totals = defaultdict(lambda: [0.0, 0])
        today = fields.Date.context_today(self)
        for journal, currency, amount, count in self.env['l10n_latam.check']._read_group(
            domain, [journal_field, 'payment_id.currency_id'], ['amount:sum', '__count'],
        ):
            company = journal.company_id
            journal_currency = journal.currency_id or self.env['res.currency'].browse(company.sudo().currency_id.id)
            totals[journal][0] += currency._convert(amount, journal_currency, company, today)
            totals[journal][1] += count
        return totals

    def action_l10n_pdc_open_received_checks(self):
        return self._l10n_pdc_get_checks_action('l10n_latam_check.action_third_party_check', {
            'search_default_current_journal_id': self.id,
            'search_default_pdc_received': True,
        })

    def action_l10n_pdc_open_checks_to_clear(self):
        return self._l10n_pdc_get_checks_action('l10n_latam_check.action_third_party_check', {
            'search_default_current_journal_id': self.id,
            'search_default_pdc_deposited': True,
        })

    def action_l10n_pdc_open_handed_checks(self):
        return self._l10n_pdc_get_checks_action('l10n_latam_check.action_own_check', {
            'search_default_original_journal_id': self.id,
            'search_default_checks_handed': True,
        })

    def _l10n_pdc_get_checks_action(self, action_xmlid, context):
        self.ensure_one()
        return {**self.env['ir.actions.act_window']._for_xml_id(action_xmlid), 'context': context}
