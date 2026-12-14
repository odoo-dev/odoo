from odoo import fields, models


class UomUom(models.Model):
    _inherit = 'uom.uom'

    l10n_uz_edi_uom_code = fields.Char(
        string="Uzbek UoM Code",
        help="State-approved unit of measure code used on Uzbek e-invoices.",
    )
