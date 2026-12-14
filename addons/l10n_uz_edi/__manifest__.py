{
    'name': 'Uzbekistan - E-invoicing',
    'icon': '/account/static/description/l10n.png',
    'countries': ['uz'],
    'summary': "Mandatory e-invoice data, validation and operator-neutral document for Uzbekistan",
    'description': """
Uzbekistan E-invoicing
======================

Holds the data required on Uzbek e-invoices (IKPU codes, UoM codes, MFO, contract reference,
invoice type), checks it when an invoice is posted and builds an operator-neutral document
that the operator adapters (Didox, Faktura.uz, ...) serialise and send.
    """,
    'category': 'Accounting/Localizations/EDI',
    'depends': [
        'l10n_uz',
        'account_debit_note',
    ],
    'data': [
        'data/clearing_label_data.xml',
        'views/account_move_views.xml',
        'views/product_template_views.xml',
        'views/uom_uom_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
