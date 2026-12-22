# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _l10n_kr_has_uninvoiced_supply_up_to(self, supply_date):
        # EXTENDS 'l10n_kr_sale'
        if super()._l10n_kr_has_uninvoiced_supply_up_to(supply_date):
            return True
        timesheet_lines = self.filtered(lambda line: line.product_id and line.product_id._is_delivered_timesheet())
        if not timesheet_lines:
            return False
        domain = (
            Domain(timesheet_lines._timesheet_compute_delivered_quantity_domain())
            & Domain('so_line', 'in', timesheet_lines.ids)
            & Domain('date', '<=', supply_date)
            & (Domain('reinvoice_move_id', '=', False) | Domain('reinvoice_move_id.state', '=', 'cancel'))
        )
        return bool(self.env['account.analytic.line'].sudo().search_count(domain, limit=1))
