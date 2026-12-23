# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class DndPlayer(models.Model):
    _name = 'dnd.player'
    _description = "D&D Player"
    _order = 'name, id'

    # Fields a player may change on the player he owns. Anything else is for the game master.
    PLAYER_WRITABLE_FIELDS = frozenset({'coins', 'hp'})

    name = fields.Char(required=True)
    user_id = fields.Many2one(
        'res.users', string="Linked User", index='btree_not_null', ondelete='set null',
        groups='dnd.group_dnd_game_master',
        help="The user playing this character. He can then manage its coins and hit points.",
    )
    race = fields.Selection([
        ('dragonborn', "Dragonborn"),
        ('dwarf', "Dwarf"),
        ('elf', "Elf"),
        ('gnome', "Gnome"),
        ('half_elf', "Half-Elf"),
        ('half_orc', "Half-Orc"),
        ('halfling', "Halfling"),
        ('human', "Human"),
        ('tiefling', "Tiefling"),
    ], required=True, default='human')
    character_class = fields.Selection([
        ('barbarian', "Barbarian"),
        ('bard', "Bard"),
        ('cleric', "Cleric"),
        ('druid', "Druid"),
        ('fighter', "Fighter"),
        ('monk', "Monk"),
        ('paladin', "Paladin"),
        ('ranger', "Ranger"),
        ('rogue', "Rogue"),
        ('sorcerer', "Sorcerer"),
        ('warlock', "Warlock"),
        ('wizard', "Wizard"),
    ], string="Class", required=True, default='fighter')
    armor_class = fields.Integer(string="Armor Class", default=10)
    coins = fields.Integer(default=0)
    hp = fields.Integer(string="HP", default=10)
    max_hp = fields.Integer(string="Max HP", default=10)
    item_ids = fields.One2many('dnd.item', 'player_id', string="Items")
    is_mine = fields.Boolean(compute='_compute_is_mine')

    _coins_positive = models.Constraint('CHECK(coins >= 0)', "A player cannot have negative coins.")
    _max_hp_positive = models.Constraint('CHECK(max_hp > 0)', "Max HP must be strictly positive.")
    _user_unique = models.Constraint('UNIQUE(user_id)', "A user can only play one character.")
    _armor_class_positive = models.Constraint('CHECK(armor_class >= 0)', "Armor Class cannot be negative.")

    @api.constrains('hp', 'max_hp')
    def _check_hp(self):
        for player in self:
            if not 0 <= player.hp <= player.max_hp:
                raise ValidationError(self.env._(
                    "The HP of %(player)s must be between 0 and %(max_hp)s.",
                    player=player.name, max_hp=player.max_hp,
                ))

    @api.depends_context('uid')
    def _compute_is_mine(self):
        for player in self:
            player.is_mine = player.sudo().user_id == self.env.user

    def _is_game_master(self):
        return self.env.su or self.env.user.has_group('dnd.group_dnd_game_master')

    def write(self, vals):
        if not self._is_game_master() and set(vals) - self.PLAYER_WRITABLE_FIELDS:
            raise AccessError(self.env._("Only the game master can change this information about a player."))
        return super().write(vals)

    def action_full_heal(self):
        for player in self:
            player.hp = player.max_hp
        return True

    def action_change_coins(self, amount):
        """ Add ``amount`` coins (remove them when negative); the purse never goes below 0. """
        for player in self:
            player.coins = max(player.coins + int(amount), 0)
        return True

    def action_change_hp(self, amount):
        """ Heal by ``amount`` (take a hit when negative), staying between 0 and the max HP. """
        for player in self:
            player.hp = min(max(player.hp + int(amount), 0), player.max_hp)
        return True
