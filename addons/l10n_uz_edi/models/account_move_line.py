from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    l10n_uz_edi_ikpu_code = fields.Char(
        string="IKPU Code",
        compute='_compute_l10n_uz_edi_ikpu_code',
        store=True,
        readonly=False,
        help="IKPU code of the line on the e-invoice. Defaults to the IKPU code of the product.",
    )

    @api.depends('product_id')
    def _compute_l10n_uz_edi_ikpu_code(self):
        for line in self:
            if line.product_id:
                line.l10n_uz_edi_ikpu_code = line.product_id.product_tmpl_id.l10n_uz_edi_ikpu_code
            else:
                line.l10n_uz_edi_ikpu_code = line.l10n_uz_edi_ikpu_code
