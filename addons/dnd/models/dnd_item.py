# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class DndItem(models.Model):
    _name = 'dnd.item'
    _description = "D&D Item"
    _order = 'player_id, name, id'

    name = fields.Char(required=True)
    category = fields.Selection([
        ('amulet', "Amulet"),
        ('armor', "Armor"),
        ('axe', "Axe"),
        ('bow', "Bow"),
        ('dagger', "Dagger"),
        ('helmet', "Helmet"),
        ('potion', "Potion"),
        ('ring', "Ring"),
        ('scroll', "Scroll"),
        ('shield', "Shield"),
        ('staff', "Staff"),
        ('sword', "Sword"),
        ('wand', "Wand"),
        ('other', "Other"),
    ], required=True, default='other')
    rarity = fields.Selection([
        ('common', "Common"),
        ('uncommon', "Uncommon"),
        ('rare', "Rare"),
        ('epic', "Epic"),
        ('mythical', "Mythical"),
        ('legendary', "Legendary"),
    ], required=True, default='common')
    player_id = fields.Many2one('dnd.player', string="Player", required=True, index=True, ondelete='cascade')
