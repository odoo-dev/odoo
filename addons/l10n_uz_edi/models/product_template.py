from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    l10n_uz_edi_ikpu_code = fields.Char(
        string="IKPU Code",
        help="Identification code of the product or service (MXIK) from the state catalogue, required on every e-invoice line.",
    )
    l10n_uz_edi_ikpu_name = fields.Char(
        string="IKPU Name",
        help="Name of the product or service in the state catalogue.",
    )
    l10n_uz_edi_package_code = fields.Char(
        string="Package Code",
        help="Package code of the IKPU in the state catalogue.",
    )
