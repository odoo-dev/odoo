# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.tools.partner_identifiers import get_non_prefixed_identifier

from odoo.addons.base.models.res_partner import additional_identifier_field


class ResPartner(models.Model):
    _inherit = 'res.partner'

    l10n_nl_sbr_ob_nummer = fields.Char(**additional_identifier_field('l10n_nl_sbr_ob_nummer', 'NL_OB'))

    @api.depends('vat')
    def _compute_available_additional_identifiers_metadata(self):
        super()._compute_available_additional_identifiers_metadata()
        for partner in self:
            metadata = partner.available_additional_identifiers_metadata
            if not metadata or 'NL_OB' not in metadata or not partner.vat:
                continue
            if ob_placeholder := get_non_prefixed_identifier('NL', partner.vat):
                partner.available_additional_identifiers_metadata = {
                    **metadata,
                    'NL_OB': {**metadata['NL_OB'], 'placeholder': ob_placeholder},
                }
