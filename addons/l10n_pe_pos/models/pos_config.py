# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    def get_limited_partners_loading(self, offset=0):
        partner_ids = super().get_limited_partners_loading(offset)
        cf_partner_id_tuple = (self.env.ref('l10n_pe_pos.partner_pe_cf').id,)
        if cf_partner_id_tuple not in partner_ids:
            partner_ids.append(cf_partner_id_tuple)
        return partner_ids

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if read_records and self.env.company.country_id.code == "PE":
            read_records[0]['_consumidor_final_anonimo_id'] = self.env.ref('l10n_pe_pos.partner_pe_cf').id
        return read_records
