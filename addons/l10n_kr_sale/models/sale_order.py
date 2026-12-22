# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import defaultdict

from odoo import api, fields, models

from odoo.addons.l10n_kr.models.res_partner import L10N_KR_ISSUANCE_TYPES


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    l10n_kr_issuance_type = fields.Selection(
        selection=L10N_KR_ISSUANCE_TYPES,
        string="Proof of Issuance",
        compute='_compute_l10n_kr_issuance_type',
        store=True,
        readonly=False,
        init_storage=lambda model: None,
        help="South Korean government-verified proof of issuance used to legally justify this transaction. "
             "Propagated to the customer invoice when it is created.",
    )

    @api.depends('partner_id.commercial_partner_id', 'country_code')
    def _compute_l10n_kr_issuance_type(self):
        for order in self:
            if order.country_code == 'KR':
                order.l10n_kr_issuance_type = order.partner_id.commercial_partner_id.l10n_kr_default_issuance_type
            else:
                order.l10n_kr_issuance_type = False

    def _get_invoice_grouping_keys(self):
        # EXTENDS 'sale' - orders classified under different proofs of issuance are reported
        # under different VAT boxes, so they must not be merged into a single invoice.
        return super()._get_invoice_grouping_keys() + ['l10n_kr_issuance_type']

    def _prepare_invoice(self):
        # EXTENDS 'sale'
        values = super()._prepare_invoice()
        if self.company_id.account_fiscal_country_id.code == 'KR':
            values['l10n_kr_issuance_type'] = self.l10n_kr_issuance_type
            if supply_up_to := self.env.context.get('l10n_kr_supply_up_to'):
                values['invoice_date'] = supply_up_to
        return values

    def _create_account_invoices(self, invoice_vals_list):
        # EXTENDS 'sale'
        if self.env.context.get('l10n_kr_split_by_tax_group'):
            invoice_vals_list = [
                split_vals
                for invoice_vals in invoice_vals_list
                for split_vals in self._l10n_kr_split_invoice_vals_by_tax_group(invoice_vals)
            ]
        return super()._create_account_invoices(invoice_vals_list)

    def _l10n_kr_split_invoice_vals_by_tax_group(self, invoice_vals):
        """Split the values of an invoice into one invoice per set of tax groups of its product lines.

        The sections and notes are left out, except the combo headers: they carry the invoiced
        quantity of their combo order line, so each one goes with the first of its items.
        """
        AccountMoveLine = self.env['account.move.line']
        lines_by_tax_groups = defaultdict(list)
        combo_header = None
        for command in invoice_vals['invoice_line_ids']:
            line_vals = command[2]
            move_line = AccountMoveLine.new({
                'tax_ids': line_vals.get('tax_ids', []),
                'sale_line_ids': line_vals.get('sale_line_ids', []),
            })
            if line_vals.get('display_type') != 'product':
                if move_line.sale_line_ids.product_id.type == 'combo':
                    combo_header = command
                continue
            tax_groups = move_line.tax_ids.flatten_taxes_hierarchy().tax_group_id
            if combo_header:
                lines_by_tax_groups[tax_groups].append(combo_header)
                combo_header = None
            lines_by_tax_groups[tax_groups].append(command)

        # Keep all the lines when the invoice doesn't get split: the sections and notes (except combo headers) are only
        # dropped from the invoices that are actually split.
        if len(lines_by_tax_groups) <= 1:
            return [invoice_vals]
        return [
            {**invoice_vals, 'invoice_line_ids': line_commands}
            for line_commands in lines_by_tax_groups.values()
        ]
