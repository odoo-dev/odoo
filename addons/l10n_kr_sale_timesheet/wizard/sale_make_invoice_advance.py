# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    def _create_invoices(self, sale_orders):
        # EXTENDS 'sale_timesheet'
        if self.l10n_kr_is_monthly_consolidation:
            self.date_start_invoice_timesheet = False
            self.date_end_invoice_timesheet = self.l10n_kr_supply_up_to
            sale_orders = sale_orders.with_context(
                l10n_kr_supply_up_to=self.l10n_kr_supply_up_to,
                l10n_kr_split_by_tax_group=self.l10n_kr_split_by_tax_group,
            )
        return super()._create_invoices(sale_orders)
