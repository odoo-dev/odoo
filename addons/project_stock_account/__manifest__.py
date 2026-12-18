# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Project Stock Account',
    'description': """
Creates analytic entries on the project when its transfers are validated, for operation types with analytic costs enabled.
""",
    'summary': 'Record the cost of transferred products on the projects analytic accounts.',
    'category': 'Services/Project',
    'depends': ['stock_account', 'project_stock'],
    'data': [
        'views/stock_picking_type_views.xml',
    ],
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
