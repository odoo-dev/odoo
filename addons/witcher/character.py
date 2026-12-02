from odoo import fields, models


class Character(models.Model):
    _name = 'witcher.character'
    _description = 'Character'

    name = fields.Char(required=True)
    crafted_potion_ids = fields.One2many('witcher.potion', 'alchemist_id')
