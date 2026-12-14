# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    l10n_uz_edi_contract_number = fields.Char(
        string="Contract Number",
        tracking=True,
        help="Number of the contract the order is placed under. Carried over to the Uzbek e-invoice.",
    )
    l10n_uz_edi_contract_date = fields.Date(
        string="Contract Date",
        tracking=True,
        help="Date of the contract the order is placed under. Carried over to the Uzbek e-invoice.",
    )

    def _prepare_invoice(self):
        # EXTENDS 'sale'
        values = super()._prepare_invoice()
        if self.country_code == 'UZ':
            values.update({
                'l10n_uz_edi_contract_number': self.l10n_uz_edi_contract_number,
                'l10n_uz_edi_contract_date': self.l10n_uz_edi_contract_date,
            })
        return values

    def _create_invoices(self, final=False, grouped=False):
        # EXTENDS 'sale'
        if not grouped and len(self) > 1:
            self._l10n_uz_edi_check_invoice_contracts(final)
        return super()._create_invoices(final=final, grouped=grouped)

    def _l10n_uz_edi_check_invoice_contracts(self, final=False):
        """ An Uzbek e-invoice belongs to exactly one contract: refuse to merge orders placed under different
        contracts into one invoice. The orders are grouped as `_create_invoices` groups their invoice values,
        where the values of the first order would silently win. """
        grouping_keys = self._get_invoice_grouping_keys()
        orders_by_group = {}
        for order in self.filtered(lambda o: o.country_code == 'UZ'):
            order = order.with_company(order.company_id)
            if all(line.display_type for line in order._get_invoiceable_lines(final)):
                continue
            invoice_vals = order._prepare_invoice()
            group_key = tuple(invoice_vals.get(key) for key in grouping_keys)
            orders_by_group.setdefault(group_key, self.env['sale.order'])
            orders_by_group[group_key] |= order
        for orders in orders_by_group.values():
            contracts = {
                (order.l10n_uz_edi_contract_number or False, order.l10n_uz_edi_contract_date or False)
                for order in orders
            }
            if len(contracts) > 1:
                raise UserError(self.env._(
                    "Orders %s are placed under different contracts and cannot be invoiced together: "
                    "an e-invoice belongs to a single contract. Invoice them separately.",
                    ', '.join(orders.mapped('name')),
                ))
