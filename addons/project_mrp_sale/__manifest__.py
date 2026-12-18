# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "MRP Project Sale",
    'description': """
Classifies manufacturing order costs under a Manufacturing Orders line in the project profitability report instead of Other Costs.
""",
    'summary': 'Show manufacturing order costs on their own line in project profitability.',
    'category': 'Services/Project',
    'depends': ['project_mrp', 'sale_mrp', 'sale_project'],
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
