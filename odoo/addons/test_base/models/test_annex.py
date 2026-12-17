from odoo import api, fields, models


class TestOrmAnnex(models.Model):
    _name = 'test_orm.annex'
    _description = 'Test ORM Annex'

    name = fields.Char()
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft')
    note = fields.Text(annex='notes')
    label = fields.Char(annex='notes', translate=True)
    partner_id = fields.Many2one('res.partner', annex='extra', ondelete='set null')
    amount = fields.Float(annex='extra')
    flag = fields.Boolean(annex='extra')
    priority = fields.Integer(annex='extra', default=5)
    total = fields.Float(compute='_compute_total', store=True, annex='extra')
    parent_id = fields.Many2one('test_orm.annex', annex='extra')
    code = fields.Char(company_dependent=True, annex='extra')

    _amount_positive = models.Constraint('CHECK (amount >= 0)', "The amount must be positive.")
    _partner_amount_idx = models.Index("(partner_id, amount) WHERE flag IS TRUE AND code->>'1' IS NULL")
    _name_idx = models.Index("(name) WHERE state = 'done'")

    @api.depends('amount')
    def _compute_total(self):
        for record in self:
            record.total = record.amount * 2
