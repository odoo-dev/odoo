{
    'name': "Republic of Korea - Sales Timesheet",
    'countries': ['kr'],
    'category': 'Accounting/Localizations/Sale',
    'description': """
Bridge module between the Korean sales localization and Sales Timesheet, invoicing the timesheets
up to the supply date of monthly consolidated tax invoices.
    """,
    'depends': ['l10n_kr_sale', 'sale_timesheet'],
    'auto_install': True,
    'data': [
        'wizard/sale_make_invoice_advance_views.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
