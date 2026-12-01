{
    'name': 'Kosovo - Accounting',
    'icon': '/account/static/description/l10n.png',
    'countries': ['xk'],
    'author': 'Odoo S.A.',
    'category': 'Accounting/Localizations/Account Charts',
    'description': """
This is the base module to manage the accounting chart of Kosovo.
""",
    'depends': ['account'],
    'data': [
        'data/tax_report.xml',
        'views/report_invoice.xml',
    ],
    'demo': [
        'demo/demo_company.xml',
    ],
    'auto_install': ['account'],
    'license': 'LGPL-3',
}
