{
    'name': 'Kosovo - Accounting',
    'icon': '/account/static/description/l10n.png',
    'countries': ['xk'],
    'version': '1.0',
    'category': 'Accounting/Localizations/Account Charts',
    'description': """
Kosovo base localization: chart of accounts (IFRS for SMEs), taxes (18% and 8%),
fiscal positions, monthly VAT return (form TV), and VAT books.
    """,
    'website': 'https://www.odoo.com/documentation/latest/applications/finance/fiscal_localizations.html',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'data/tax_report.xml',
        'views/res_partner_views.xml',
    ],
    'demo': [
        'demo/demo_company.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
