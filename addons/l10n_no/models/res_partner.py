from odoo import fields, models

from odoo.addons.base.models.res_partner import additional_identifier_field


class ResPartner(models.Model):
    _inherit = 'res.partner'

    l10n_no_bronnoysund_number = fields.Char(
        string='Register of Legal Entities (Brønnøysund Register Center)',
        **additional_identifier_field('l10n_no_bronnoysund_number', 'NO_EN'),
    )

    def _deduce_country_code(self):
        self.ensure_one()
        if self._get_additional_identifier('NO_EN'):
            return 'NO'
        return super()._deduce_country_code()
