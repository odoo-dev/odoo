import math
from collections import defaultdict
from datetime import UTC

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    pack_lot_ids = fields.One2many('pos.pack.operation.lot', 'pos_order_line_id', string='Lot/serial Number')

    def _get_qty_to_move(self):
        """Return the quantity that this line must actually move in stock.

        This can be lower than the ordered quantity when part of it was already delivered through
        another document, e.g. the delivery of a settled sale order. See `pos_sale_stock`.
        """
        self.ensure_one()
        return self.qty

    def _get_qty_per_lot(self):
        self.ensure_one()
        return math.copysign(1, self.qty) if self.product_id.tracking == 'serial' else self.qty

    def write(self, vals):
        if vals.get('pack_lot_line_ids'):
            for pl in vals.get('pack_lot_ids'):
                if pl[2].get('server_id'):
                    pl[2]['id'] = pl[2]['server_id']
                    del pl[2]['server_id']
        return super().write(vals)

    @api.model
    def get_existing_lots(self, company_id, config_id, product_id):
        """
        Return the lots that are still available in the given company.
        The lot is available if its quantity in the corresponding stock_quant and pos stock location is > 0,
        once the quantities used by PoS orders whose picking is not created yet are deducted.
        """
        self.check_access('read')
        pos_config = self.env['pos.config'].browse(config_id)
        if not pos_config:
            raise UserError(self.env._('No PoS configuration found'))

        product = self.env['product.product'].browse(product_id)
        locations = pos_config.picking_type_id.default_location_src_id.child_internal_location_ids
        domain = [
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company_id),
            ('product_id', '=', product_id),
            ('location_id', 'in', locations.ids),
            ('quantity', '>', 0),
            ('lot_id', '!=', False),
        ]

        groups = self.sudo().env['stock.quant']._read_group(
            domain=domain,
            groupby=['lot_id'],
            aggregates=['quantity:sum'],
        )
        pending_qties = self._get_pending_pos_lot_qties(product, locations)

        result = []
        has_lot_expiration_date = 'expiration_date' in self.env['stock.lot']._fields
        for lot_recordset, total_quantity in groups:
            available_quantity = total_quantity - pending_qties.get((product, lot_recordset.name), 0)
            if lot_recordset and product.uom_id.compare(available_quantity, 0) > 0:
                result.append({
                    'id': lot_recordset.id,
                    'name': lot_recordset.name,
                    'product_qty': available_quantity,
                    'expiration_date': lot_recordset.expiration_date if has_lot_expiration_date else False,
                })

        return result

    @api.model
    def get_unavailable_lots(self, config_id, order_uuid, lot_lines):
        self.check_access('read')
        pos_config = self.env['pos.config'].browse(config_id).exists()
        if not pos_config:
            raise UserError(self.env._('No PoS configuration found'))
        requested_qties = defaultdict(float)
        for product_id, lot_name, qty in lot_lines:
            requested_qties[self.env['product.product'].browse(product_id), lot_name] += qty
        excluded_orders = self.env['pos.order'].sudo().search([('uuid', '=', order_uuid)]) if order_uuid else None
        conflicts = self._get_pos_lot_conflicts(requested_qties, pos_config, excluded_orders)
        return [lot_name for _product, lot_name in conflicts]

    @api.model
    def _get_pending_pos_lot_qties(self, products, locations, excluded_orders=None):
        """Return the lot quantities sold by PoS orders that do not have a picking yet,
        e.g. when the stock is only updated at the session closing.

        :return: dict {(product.product, lot_name): quantity}
        """
        domain = [
            ('product_id', 'in', products.ids),
            ('lot_name', '!=', False),
            ('order_id.state', 'in', ['paid', 'done']),
            ('order_id.picking_ids', '=', False),
            ('order_id.session_id.state', '!=', 'closed'),
            ('order_id.config_id.picking_type_id.default_location_src_id', 'in', locations.ids),
        ]
        if excluded_orders:
            domain.append(('order_id', 'not in', excluded_orders.ids))
        pending_qties = defaultdict(float)
        for pack_lot in self.env['pos.pack.operation.lot'].sudo().search(domain):
            line = pack_lot.pos_order_line_id
            pending_qties[line.product_id, pack_lot.lot_name] += line._get_qty_per_lot()
        return pending_qties

    @api.model
    def _get_pos_lot_conflicts(self, requested_qties, pos_config, excluded_orders=None):
        """Return the (product.product, lot_name) keys of ``requested_qties`` that are already
        sold by other PoS orders whose picking is not created yet, with not enough stock left.
        """
        products = self.env['product.product'].union(*(product for product, _lot_name in requested_qties))
        locations = pos_config.picking_type_id.default_location_src_id.child_internal_location_ids
        pending_qties = self._get_pending_pos_lot_qties(products, locations, excluded_orders)
        if not pending_qties:
            return []
        quant_groups = self.env['stock.quant'].sudo()._read_group(
            domain=[
                ('company_id', 'in', [False, pos_config.company_id.id]),
                ('product_id', 'in', products.ids),
                ('location_id', 'in', locations.ids),
                ('lot_id', '!=', False),
            ],
            groupby=['product_id', 'lot_id'],
            aggregates=['quantity:sum'],
        )
        on_hand_qties = {(product, lot.name): quantity for product, lot, quantity in quant_groups}
        conflicts = []
        for key, requested_qty in requested_qties.items():
            pending_qty = pending_qties.get(key, 0)
            product = key[0]
            if product.uom_id.compare(pending_qty, 0) > 0 and product.uom_id.compare(requested_qty, on_hand_qties.get(key, 0) - pending_qty) > 0:
                conflicts.append(key)
        return conflicts

    @api.model
    def _load_pos_data_fields(self, config):
        pos_data_fields = super()._load_pos_data_fields(config)
        pos_data_fields.append('pack_lot_ids')
        return pos_data_fields

    def _prepare_procurement_values(self):
        """ Prepare specific key for moves or other components that will be created from a stock rule
        coming from a sale order line. This method could be override in order to add other custom key that could
        be used in move/po creation.
        """
        self.ensure_one()
        # Use the delivery date if there is else use date_order and lead time
        if self.order_id.shipping_date:
            # get timezone from user
            # and convert to UTC to avoid any timezone issue
            # because shipping_date is date and date_planned is datetime
            from_zone = self.env.tz
            shipping_date = fields.Datetime.to_datetime(self.order_id.shipping_date)
            shipping_date = shipping_date.replace(tzinfo=from_zone)
            date_deadline = shipping_date.astimezone(UTC).replace(tzinfo=None)
        else:
            date_deadline = self.order_id.date_order

        return {
            'date_planned': date_deadline,
            'date_deadline': date_deadline,
            'route_ids': self.order_id.config_id.route_id,
            'warehouse_id': self.order_id.config_id.warehouse_id or False,
            'partner_id': self.order_id.partner_id.id,
            'company_id': self.order_id.company_id,
            'reference_ids': self.order_id.stock_reference_ids,
        }

    def _launch_stock_rule_from_pos_order_lines(self):
        procurements = []
        for line in self:
            line = line.with_company(line.company_id)
            if line.product_id.type != 'consu':
                continue

            product_qty = line._get_qty_to_move()
            if line.product_id.uom_id.is_zero(product_qty):
                continue

            reference_ids = line.order_id.stock_reference_ids
            if not reference_ids:
                reference_ids = self.env['stock.reference'].create(line._prepare_reference_vals())
                line.order_id.stock_reference_ids = [Command.set(reference_ids.ids)]

            values = line._prepare_procurement_values()

            procurement_uom = line.product_id.uom_id
            procurements.append(self.env['stock.rule'].Procurement(
                line.product_id, product_qty, procurement_uom,
                line.order_id.partner_id.property_stock_customer,
                line.name, line.order_id.name, line.order_id.company_id, values))
        if procurements:
            self.env['stock.rule'].run(procurements)

        # This next block is currently needed only because the scheduler trigger is done by picking confirmation rather than stock.move confirmation
        orders = self.mapped('order_id')
        for order in orders:
            pickings_to_confirm = order.picking_ids
            if pickings_to_confirm:
                # Trigger the Scheduler for Pickings
                tracked_lines = order.lines.filtered(lambda line: line.product_id.tracking in ['lot', 'serial'])
                lines_by_tracked_product = tracked_lines.grouped('product_id')
                pickings_to_confirm.action_confirm()
                for product, lines in lines_by_tracked_product.items():
                    product_id = product.id
                    moves = pickings_to_confirm.move_ids.filtered(lambda m: m.product_id.id == product_id)
                    moves.move_line_ids.unlink()
                    moves._add_mls_related_to_order(lines, are_qties_done=False)
                    moves._recompute_state()
        return True

    def _is_product_storable_fifo_avco(self):
        self.ensure_one()
        return self.product_id.is_storable and self.product_id.cost_method in ['fifo', 'average']

    def _get_product_cost_with_moves(self, moves):
        self.ensure_one()
        return moves._get_price_unit(product=self.product_id, include_consumable=True)

    def _get_stock_moves_to_consider(self, stock_moves, product):
        self.ensure_one()
        return stock_moves.filtered(lambda ml: ml.product_id.id == product.id)

    def _prepare_refund_data(self, refund_order):
        refund_data = super()._prepare_refund_data(refund_order)
        lots = self.env['pos.pack.operation.lot']
        for lot in self.pack_lot_ids:
            lots += lot.copy()
        refund_data['pack_lot_ids'] = lots
        return refund_data

    def _get_product_cost(self, at_closing=False):
        self.ensure_one()
        product = self.product_id
        if at_closing:
            stock_moves = self.order_id.session_id.picking_ids.move_ids
        else:
            stock_moves = self.order_id.picking_ids.move_ids
        cost_currency = product.sudo().cost_currency_id
        moves = self._get_stock_moves_to_consider(stock_moves, product) if stock_moves else None
        if moves and self._is_product_storable_fifo_avco():
            product_cost = self._get_product_cost_with_moves(moves)
            if cost_currency.is_zero(product_cost) and not sum(m._get_valued_qty() for m in moves):
                if self.refunded_orderline_id:
                    product_cost = self.refunded_orderline_id.total_cost / self.refunded_orderline_id.qty
                else:
                    product_cost = product.standard_price
            return product_cost
        return super()._get_product_cost(at_closing)
