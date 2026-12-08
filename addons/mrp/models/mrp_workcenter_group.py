# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api


class MrpWorkcenterGroup(models.Model):
    _name = 'mrp.workcenter.group'
    _description = 'Manufacturing Line'

    name = fields.Char('Name', required=True)
    workcenter_ids = fields.Many2many('mrp.workcenter')
    workorder_count = fields.Integer('Work Order Count', compute='_compute_workorder_count')

    @api.depends('workcenter_ids.workorder_count')
    def _compute_workorder_count(self):
        for line in self:
            line.workorder_count = sum(line.workcenter_ids.mapped('workorder_count'))
