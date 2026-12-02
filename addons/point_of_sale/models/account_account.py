from odoo import api, models
from odoo.tools import SQL


class AccountAccount(models.Model):
    _name = 'account.account'
    _inherit = ['account.account', 'pos.load.mixin']

    @api.model
    def _load_pos_data_fields(self, config):
        return [
            'id', 'non_trade',
        ]

    @api.model
    def _load_pos_data_domain(self, data):
        partners = data['res.partner']
        if not partners:
            return [('id', 'in', [])]
        partners.flush_recordset(['property_account_receivable_id'])
        rows = self.env.execute_query(SQL(
            """
            SELECT DISTINCT (property_account_receivable_id ->> %s)::int
              FROM res_partner
             WHERE id = ANY(%s)
            """,
            str(self.env.company.id),
            partners.ids,
        ))
        account_ids = [r[0] for r in rows if r[0]]
        if any(r[0] is None for r in rows):
            fallback = partners._fields['property_account_receivable_id'].get_company_dependent_fallback(partners)
            if fallback:
                account_ids.append(fallback.id)
        return [('id', 'in', account_ids)]
