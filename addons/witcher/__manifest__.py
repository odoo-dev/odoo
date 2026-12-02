# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Witcher',
    'version': '0.1',
    'category': 'Witcher',
    'sequence': 1,
    'summary': 'About the witcher',
    'website': 'https://www.odoo.com/app/witcher',
    'images': [
        'static/src/img/default_image.png',
    ],
    'depends': ['base'],
    "data": [
        'security/ir.access.csv',
        'views/potion_views.xml',
    ],
    'demo': [],
    'other_files': [],
    'application': True,
    'assets': {},
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
    'uninstall_hook': 'uninstall_hook',
}
