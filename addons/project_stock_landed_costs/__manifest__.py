# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Project Stock Landed Costs',
    'description': """
Applies the project's analytic distribution to the landed cost entries of transfers linked to a project.
""",
    'summary': 'Charge landed costs of transfers to their project.',
    'category': 'Services/Project',
    'depends': ['project_stock_account', 'stock_landed_costs'],
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
