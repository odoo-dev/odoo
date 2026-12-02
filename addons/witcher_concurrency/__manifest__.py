# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Witcher Concurrency',
    'version': '0.1',
    'category': 'Witcher',
    'summary': 'Show how Odoo handles concurrent requests on witcher potions',
    'depends': ['witcher'],
    'data': [
        'security/ir.access.csv',
        'views/potion_views.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
