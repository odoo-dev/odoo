from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Operator adapters add their value with selection_add.
    l10n_uz_edi_operator = fields.Selection(
        selection=[],
        string="E-invoicing Operator",
        help="Licensed operator through which the e-invoices of this company are sent to the state system.",
    )
