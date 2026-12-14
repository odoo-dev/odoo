{
    'name': "Uzbekistan - E-invoicing for Sales",
    'category': 'Accounting/Localizations/EDI',
    'description': """
Bridge module between the Uzbek e-invoicing and Sales: the contract entered on the sales order
is carried over to the invoices created from it.
    """,
    'depends': ['l10n_uz_edi', 'sale'],
    'auto_install': True,
    'data': [
        'views/sale_order_views.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
