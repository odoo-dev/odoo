# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _create_invoices(self, final=False, grouped=False):
        # EXTENDS 'sale'
        if not (supply_up_to := self.env.context.get('l10n_kr_supply_up_to')):
            return super()._create_invoices(final=final, grouped=grouped)

        qty_by_line = self.order_line._l10n_kr_get_goods_qty_to_invoice_up_to(supply_up_to)
        for line, qty_to_invoice in qty_by_line.items():
            line.qty_to_invoice = qty_to_invoice
        invoices = super()._create_invoices(final=final, grouped=grouped)
        # Order lines with nothing to invoice up to the supply date keep their qty_to_invoice at 0, as no invoice
        # changes their qty_invoiced to trigger a recompute. That value only applied to the invoicing above:
        # recompute it.
        self.env['sale.order.line'].concat(qty_by_line)._compute_qty_to_invoice()
        return invoices
