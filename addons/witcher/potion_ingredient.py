from odoo import fields, models


class PotionIngredient(models.Model):
    _name = 'witcher.potion.ingredient'
    _description = 'Ingredient for potions'
    _order = 'name'

    name = fields.Char(required=True)
    potion_ids = fields.Many2many('witcher.potion', string='Potions')
