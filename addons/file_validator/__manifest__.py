# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': "File Validator",
    'category': 'Hidden/Tools',
    'summary': "Validate files against business rules without an XSLT 2.0 processor",
    'description': """
Python ports of the Schematron rule sets used to validate e-invoicing files (EN 16931, Peppol BIS Billing 3.0, ...).

The official Schematrons use XPath 2.0 (queryBinding="xslt2") while lxml only supports XSLT/XPath 1.0. Each rule set
is implemented as a subclass of ``AbstractTreeValidator`` with one method per rule.
    """,
    'depends': ['base'],
    'author': 'Odoo S.A.',
    'license': 'LGPL-3',
}
