# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Only used to track the IPA number, stored in additional_identifiers.
    l10n_pg_ipa = fields.Char(string="IPA", compute='_compute_l10n_pg_ipa', tracking=True)

    @api.depends('additional_identifiers')
    def _compute_l10n_pg_ipa(self):
        for partner in self:
            partner.l10n_pg_ipa = partner._get_additional_identifier('PG_IPA')

    @api.depends('additional_identifiers', 'country_code')
    def _compute_is_company(self):
        # In Papua New Guinea, individuals also have a TIN: only the IPA registration makes a company.
        pg_partners = self.filtered(lambda p: p.country_code == 'PG')
        for partner in pg_partners:
            partner.is_company = (
                partner.commercial_partner_id == partner
                and bool((partner.additional_identifiers or {}).get('PG_IPA'))
            )
        super(ResPartner, self - pg_partners)._compute_is_company()
