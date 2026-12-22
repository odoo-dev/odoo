# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.tools import date_utils


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    def _default_l10n_kr_supply_up_to(self):
        last_month = date_utils.subtract(fields.Date.context_today(self.with_context(tz='Asia/Seoul')), months=1)
        return date_utils.end_of(last_month, 'month')

    l10n_kr_is_monthly_consolidation = fields.Boolean(compute='_compute_l10n_kr_is_monthly_consolidation')
    l10n_kr_supply_up_to = fields.Date(
        string="Supply up to",
        default=_default_l10n_kr_supply_up_to,
        help="Only the goods delivered and the timesheets recorded up to this date are invoiced. "
             "It is used as the date of the monthly consolidated tax invoices.",
    )
    l10n_kr_split_by_tax_group = fields.Boolean(
        string="Split by Tax Type",
        default=True,
        help="Issue a separate invoice for each tax type (VAT 10%, VAT 0%, tax-exempt).",
    )
    l10n_kr_has_uninvoiced_previous_supply = fields.Boolean(compute='_compute_l10n_kr_has_uninvoiced_previous_supply')

    @api.depends('count', 'consolidated_billing', 'sale_order_ids.country_code')
    def _compute_l10n_kr_is_monthly_consolidation(self):
        for wizard in self:
            wizard.l10n_kr_is_monthly_consolidation = (
                wizard.count > 1
                and wizard.consolidated_billing
                and set(wizard.sale_order_ids.mapped('country_code')) == {'KR'}
            )

    @api.depends('l10n_kr_is_monthly_consolidation', 'l10n_kr_supply_up_to', 'sale_order_ids')
    def _compute_l10n_kr_has_uninvoiced_previous_supply(self):
        """Flag the orders still having supplies from before the month of the supply up to date to invoice.

        The supply up to date has no start: everything not invoiced yet up to it is invoiced, including the supplies
        of earlier months. A monthly consolidated tax invoice should only cover the supplies of its own month, so the
        user is warned before such supplies end up on it.
        """
        for wizard in self:
            if not wizard.l10n_kr_is_monthly_consolidation or not wizard.l10n_kr_supply_up_to:
                wizard.l10n_kr_has_uninvoiced_previous_supply = False
                continue
            previous_month_end = date_utils.subtract(date_utils.start_of(wizard.l10n_kr_supply_up_to, 'month'), days=1)
            wizard.l10n_kr_has_uninvoiced_previous_supply = (
                wizard.sale_order_ids._origin.order_line._l10n_kr_has_uninvoiced_supply_up_to(previous_month_end)
            )

    def _create_invoices(self, sale_orders):
        # EXTENDS 'sale'
        if self.l10n_kr_is_monthly_consolidation:
            sale_orders = sale_orders.with_context(
                l10n_kr_supply_up_to=self.l10n_kr_supply_up_to,
                l10n_kr_split_by_tax_group=self.l10n_kr_split_by_tax_group,
            )
        return super()._create_invoices(sale_orders)
