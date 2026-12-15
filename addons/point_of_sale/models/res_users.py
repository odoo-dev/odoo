# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models


class ResUsers(models.Model):
    _name = 'res.users'
    _inherit = ['res.users', 'pos.load.mixin']

    @api.model
    def _load_pos_data_domain(self, data):
        return [('id', '=', self.env.uid)]

    @api.model
    def _load_pos_data_fields(self, config):
        return ['id', 'name', 'partner_id', 'all_group_ids', 'lang']

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if read_records:
            read_records[0]['_role'] = 'manager' if self.env.ref('point_of_sale.group_pos_manager').id in read_records[0]['all_group_ids'] else 'cashier'
            del read_records[0]['all_group_ids']
        return read_records

    def _has_cash_move_permission(self):
        self.ensure_one()
        return self.has_group('point_of_sale.group_pos_manager') or self.has_group('account.group_account_invoice')

    def _has_cash_delete_permission(self):
        self.ensure_one()
        return self.has_group('point_of_sale.group_pos_manager') or self.has_group('account.group_account_basic')
