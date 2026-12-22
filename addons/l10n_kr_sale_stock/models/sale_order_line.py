# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _l10n_kr_get_goods_qty_to_invoice_up_to(self, supply_date):
        """Return the quantity to invoice of the delivered goods, limited to what was delivered up to `supply_date`.

        :return: a dict {sale.order.line: quantity to invoice}
        """
        goods_lines = self.filtered(lambda line: (
            line.state == 'sale'
            and line.invoice_policy == 'delivery'
            and line.qty_delivered_method == 'stock_move'
        ))
        dated_lines = goods_lines.with_context(
            accrual_entry_date=fields.Date.to_string(supply_date),
            tz='Asia/Seoul',
        )
        qty_by_line = {}
        for line, dated_line in zip(goods_lines, dated_lines):
            qty_to_invoice = dated_line.qty_delivered_at_date - line.qty_invoiced
            if qty_to_invoice < 0:
                # Returns are credited separately, not netted into the monthly invoice.
                qty_to_invoice = 0
            qty_by_line[line] = qty_to_invoice
        return qty_by_line

    def _l10n_kr_has_uninvoiced_supply_up_to(self, supply_date):
        # EXTENDS 'l10n_kr_sale'
        return super()._l10n_kr_has_uninvoiced_supply_up_to(supply_date) or any(
            not line.product_uom_id.is_zero(qty_to_invoice)
            for line, qty_to_invoice in self._l10n_kr_get_goods_qty_to_invoice_up_to(supply_date).items()
        )
