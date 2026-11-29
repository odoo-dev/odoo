from odoo import fields, models

from odoo.addons.base.models.res_partner import additional_identifier_field


class ResPartner(models.Model):
    _inherit = 'res.partner'

    l10n_sg_unique_entity_number = fields.Char(
        string='UEN',
        **additional_identifier_field('l10n_sg_unique_entity_number', 'SG_UEN'),
    )

    def _deduce_country_code(self):
        self.ensure_one()
        if self._get_additional_identifier('SG_UEN'):
            return 'SG'
        return super()._deduce_country_code()
