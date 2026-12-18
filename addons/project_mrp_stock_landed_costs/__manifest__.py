# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Project MRP Landed Costs',
    'description': """
Applies the project's analytic distribution to the landed cost entries of manufacturing orders linked to a project.
""",
    'summary': 'Charge landed costs of manufacturing orders to their project.',
    'category': 'Services/Project',
    'depends': ['project_mrp_account', 'mrp_landed_costs'],
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
