from odoo import fields, models


class Potion(models.Model):
    _name = 'witcher.potion'
    _description = 'Potion'
    _order = 'name'

    name = fields.Char(required=True)
    effect_description = fields.Char()
    complexity = fields.Selection([
        ('easy', 'Easy'), ('medium', 'Medium'), ('hard', 'Hard')])
    alchemist_id = fields.Many2one('witcher.character')
    ingredient_ids = fields.Many2many('witcher.potion.ingredient')
