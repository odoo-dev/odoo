# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Macau - Accounting',
    'summary': 'Chart of accounts, tourism tax and M/7 tax report for Macau',
    'icon': '/account/static/description/l10n.png',
    'countries': ['mo'],
    'category': 'Accounting/Localizations/Account Charts',
    'description': """
Chart of Accounts for Macau.
============================

Macau has no official chart of accounts. The accounts follow the lines of the Profits Tax return for
taxpayers with proper accounts (form M/1 Group A, Attachments A and B), with the official wording.

The Tourism Tax (5%) is archived by default, as only hotels and a few entertainment businesses charge it.
    """,
    'website': 'https://www.odoo.com/documentation/latest/applications/finance/fiscal_localizations.html',
    'depends': [
        'account',
    ],
    'auto_install': ['account'],
    'data': [
        'data/account.account.tag.csv',
        'data/account_tax_report_data.xml',
    ],
    'demo': [
        'demo/demo_company.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
