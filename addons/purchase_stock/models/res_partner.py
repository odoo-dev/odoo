# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta, datetime, time
from collections import defaultdict

from odoo import api, fields, models
import logging
from time import perf_counter


_logger = logging.getLogger(__name__)



class ResPartner(models.Model):
    _inherit = 'res.partner'

    purchase_line_ids = fields.One2many('purchase.order.line', 'partner_id', string="Purchase Lines")
    on_time_rate = fields.Float(
        "On-Time Delivery Rate", compute='_compute_on_time_rate',
        help="Over the past x days; the number of products received on time divided by the number of ordered products."\
            "x is either the System Parameter purchase_stock.on_time_delivery_days or the default 365")
    suggest_based_on = fields.Char(default='30_days')
    suggest_days = fields.Integer(default=7)
    suggest_percent = fields.Integer(default=100)
    group_rfq = fields.Selection(
        [('default', 'On Order'), ('day', 'Daily'), ('week', 'Weekly'), ('all', 'Always')],
        string='Group RFQ', required=True, default='default', help="Define if RFQ should be grouped \
        together based on expected arrival, except for dropship operations.\n \
        On Order: Replenishment needs will be grouped together except for MTO.\n \
        Daily: Replenishment needs will be grouped if the expected arrival is the same day\n \
        Weekly: Replenishment needs will be grouped if the expected arrival is the same week or week day\n \
        Always: Replenishment needs will always be grouped.")
    group_on = fields.Selection([
        ('default', 'Expected Date'),
        ('1', 'Monday'),
        ('2', 'Tuesday'),
        ('3', 'Wednesday'),
        ('4', 'Thursday'),
        ('5', 'Friday'),
        ('6', 'Saturday'),
        ('7', 'Sunday'),
    ], string='Week Day', required=True, default='default')

    @api.depends('purchase_line_ids')
    def _compute_on_time_rate(self):
        date_order_days_delta = int(self.env['ir.config_parameter'].sudo().get_param('purchase_stock.on_time_delivery_days', default='365'))
        line_domain = [
            ('partner_id', 'in', self.ids),
            ('date_order', '>', fields.Date.today() - timedelta(date_order_days_delta)),
            ('qty_received', '!=', 0),
            ('order_id.state', '=', 'purchase'),
            ('product_id', 'in', self.env['product.product'].sudo()._search([('type', '!=', 'service')])),
        ]
        # Aggregate in SQL: a partner can have a huge number of lines/moves, and
        # fetching them all as records exhausts the memory (cache insertion).
        PurchaseLine = self.env['purchase.order.line']
        ordered_by_partner = dict(PurchaseLine._read_group(line_domain, ['partner_id'], ['product_uom_qty:sum']))
        # Days are compared in UTC, like the former `datetime.date()` comparison.
        move_groups = self.env['stock.move'].with_context(tz='UTC')._read_group(
            [('purchase_line_id', 'in', PurchaseLine._search(line_domain)), ('state', '=', 'done')],
            ['purchase_line_id.partner_id', 'purchase_line_id.date_planned:day', 'date:day'],
            ['quantity:sum'],
        )
        on_time_by_partner = defaultdict(float)
        for partner, planned_day, done_day, quantity in move_groups:
            if planned_day and done_day <= planned_day:
                on_time_by_partner[partner] += quantity
        for partner in self:
            ordered = ordered_by_partner.get(partner)
            # use negative number to indicate no data
            partner.on_time_rate = on_time_by_partner[partner] / ordered * 100 if ordered else -1
