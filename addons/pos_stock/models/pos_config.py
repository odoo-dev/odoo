# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    def _default_warehouse_id(self):
        return self.env['stock.warehouse'].search(self.env['stock.warehouse']._check_company_domain(self.env.company), limit=1)

    def _default_picking_type_id(self):
        warehouse = self._default_warehouse_id()
        if not warehouse.pos_type_id:
            warehouse._create_missing_pos_picking_types()
        return warehouse.pos_type_id.id

    picking_type_id = fields.Many2one(
        'stock.picking.type',
        string='Operation Type',
        default=_default_picking_type_id,
        required=True,
        domain=lambda self: [('code', '=', 'outgoing'), ('warehouse_id.company_id', '=', self.env.company.id)],
        ondelete='restrict')
    ship_later = fields.Boolean(string="Ship Later")
    warehouse_id = fields.Many2one('stock.warehouse', compute='_compute_warehouse_id', store=True, readonly=False, precompute=True, ondelete='restrict')
    route_id = fields.Many2one('stock.route', string="Specific route for products delivered later.")

    @api.model_create_multi
    def create(self, vals_list):
        if not self._default_warehouse_id():
            self.env['stock.warehouse'].create({
                'code': vals_list[0].get('name')[:3],  # first 3 characters of pos.config name
                'company_id': self.env.company.id,
            })

        return super().create(vals_list)

    @api.depends('picking_type_id')
    def _compute_warehouse_id(self):
        for config in self:
            config.warehouse_id = config.picking_type_id.warehouse_id or config._default_warehouse_id()
