# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict

from odoo import api, fields, models, _


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    purchase_order_count = fields.Integer(
        "Number of Purchase Order Generated",
        compute='_compute_purchase_order_count',
        groups='purchase.group_purchase_user')

    @api.depends('order_line.purchase_line_ids.order_id')
    def _compute_purchase_order_count(self):
        reinvoiced_purchases_per_order = self._get_reinvoiced_purchase_orders_per_order()
        for order in self:
            order.purchase_order_count = len(
                order._get_purchase_orders() | reinvoiced_purchases_per_order[order._origin.id]
            )

    def _action_confirm(self):
        result = super(SaleOrder, self)._action_confirm()
        for order in self:
            order.order_line.sudo()._purchase_service_generation()
        return result

    def _action_cancel(self):
        result = super()._action_cancel()
        # When a sale person cancel a SO, he might not have the rights to write
        # on PO. But we need the system to create an activity on the PO (so 'write'
        # access), hence the `sudo`.
        self.sudo()._activity_cancel_on_purchase()
        return result

    def action_view_purchase_orders(self):
        self.ensure_one()
        purchase_orders = self._get_purchase_orders() | self._get_reinvoiced_purchase_orders_per_order()[self._origin.id]
        action = self.env['ir.actions.act_window']._for_xml_id('purchase.purchase_form_action')
        action['context'] = {'create': False}
        if len(purchase_orders) == 1:
            action.update({
                'views': [(self.env.ref('purchase.purchase_order_form').id, 'form')],
                'res_id': purchase_orders.id,
            })
        else:
            action.update({
                'name': _("Purchase Order generated from %s", self.name),
                'domain': [('id', 'in', purchase_orders.ids)],
            })
        return action

    def _get_purchase_orders(self):
        return self.order_line.purchase_line_ids.order_id

    def _get_reinvoiced_purchase_orders_per_order(self):
        """Return, per sales order id, the purchase orders whose vendor bills re-invoiced products
        on the sales order."""
        purchases_per_order = defaultdict(lambda: self.env['purchase.order'])
        for order_id, origins in self._get_reinvoice_origins_per_order().items():
            for origin in origins:
                if origin._name == 'purchase.order':
                    purchases_per_order[order_id] |= origin
        return purchases_per_order

    def _activity_cancel_on_purchase(self):
        """ If some SO are cancelled, we need to put an activity on their generated purchase. If sale lines of
            different sale orders impact different purchase, we only want one activity to be attached.
        """
        purchase_to_notify_map = {}  # map PO -> recordset of SOL as {purchase.order: set(sale.orde.liner)}

        purchase_order_lines = self.env['purchase.order.line'].search([
            ('sale_line_id', 'in', self.mapped('order_line').ids),
            ('state', '!=', 'cancel'),
            ('product_id.service_tracking', '=', 'subcontract'),
            ('company_id', 'in', self.mapped('company_id').ids),
        ])
        for purchase_line in purchase_order_lines:
            purchase_to_notify_map.setdefault(purchase_line.order_id, self.env['sale.order.line'])
            purchase_to_notify_map[purchase_line.order_id] |= purchase_line.sale_line_id

        for purchase_order, sale_order_lines in purchase_to_notify_map.items():
            purchase_order._activity_schedule_with_view('mail.mail_activity_data_warning',
                user_id=purchase_order.user_id.id or self.env.uid,
                views_or_xmlid='sale_purchase.exception_purchase_on_sale_cancellation',
                render_context={
                    'sale_orders': sale_order_lines.mapped('order_id'),
                    'sale_order_lines': sale_order_lines,
            })
