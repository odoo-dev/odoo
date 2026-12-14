from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    l10n_uz_edi_operator = fields.Selection(related='company_id.l10n_uz_edi_operator', readonly=False)
