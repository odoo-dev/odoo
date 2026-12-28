# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Post-Dated Checks',
    'category': 'Accounting/Localizations',
    'summary': 'Post-dated checks follow-up',
    'description': """
Post-dated checks follow-up on top of the checks management:

* validity period and reminder days on the check payment methods
* expiry date on the checks
* rejected checks journal
* "Due Soon" and "Expired" filters on the check lists
* check status, and buttons to deposit, bounce and return third party checks
* check totals on the bank and cash journal dashboard cards
""",
    'depends': [
        'l10n_latam_check',
    ],
    'data': [
        'security/ir.access.csv',
        'data/l10n_pdc_bounce_reason_data.xml',
        'views/account_journal_dashboard_views.xml',
        'views/account_journal_views.xml',
        'views/l10n_latam_check_views.xml',
        'views/l10n_pdc_bounce_reason_views.xml',
        'wizard/l10n_pdc_bounce_wizard_views.xml',
        'wizard/l10n_pdc_clear_wizard_views.xml',
    ],
    'post_init_hook': '_l10n_accountant_pdc_post_init',
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
