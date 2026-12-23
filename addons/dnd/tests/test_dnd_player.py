# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestDndPlayer(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_gm = new_test_user(cls.env, login='dnd_gm', groups='dnd.group_dnd_game_master')
        cls.user_player = new_test_user(cls.env, login='dnd_player', groups='dnd.group_dnd_player')
        cls.user_other = new_test_user(cls.env, login='dnd_other', groups='dnd.group_dnd_player')
        cls.player, cls.other_player = cls.env['dnd.player'].create([{
            'name': 'Aria',
            'user_id': cls.user_player.id,
            'armor_class': 14,
            'max_hp': 30,
            'hp': 20,
            'coins': 50,
        }, {
            'name': 'Borin',
            'user_id': cls.user_other.id,
            'max_hp': 40,
            'hp': 40,
        }])
        cls.item = cls.env['dnd.item'].create({
            'name': 'Vorpal Sword',
            'category': 'sword',
            'rarity': 'legendary',
            'player_id': cls.player.id,
        })

    def test_coins_and_hp_stay_in_bounds(self):
        player = self.player.with_user(self.user_player)
        player.action_change_coins(25)
        self.assertEqual(player.coins, 75)
        player.action_change_coins(-999)
        self.assertEqual(player.coins, 0, "A player cannot lose more coins than he has")

        player.action_change_hp(-5)
        self.assertEqual(player.hp, 15)
        player.action_change_hp(100)
        self.assertEqual(player.hp, 30, "Healing stops at the max HP")
        player.action_change_hp(-100)
        self.assertEqual(player.hp, 0, "Taking a hit stops at 0 HP")
        player.action_full_heal()
        self.assertEqual(player.hp, 30)

        with self.assertRaises(ValidationError):
            self.player.hp = 31

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_player_access(self):
        Player = self.env['dnd.player'].with_user(self.user_player)
        self.assertLessEqual(self.player | self.other_player, Player.search([]), "A player sees the whole squad")
        self.assertTrue(self.player.with_user(self.user_player).is_mine)
        self.assertFalse(self.other_player.with_user(self.user_player).is_mine)
        self.assertEqual(self.item.with_user(self.user_player).name, 'Vorpal Sword')

        with self.assertRaises(AccessError, msg="The linked user is hidden from players"):
            self.player.with_user(self.user_player).read(['user_id'])
        with self.assertRaises(AccessError, msg="A player only changes his own character"):
            self.other_player.with_user(self.user_player).action_change_hp(-1)
        with self.assertRaises(AccessError, msg="Read-only fields stay with the game master"):
            self.player.with_user(self.user_player).write({'armor_class': 30})
        with self.assertRaises(AccessError):
            Player.create({'name': 'Cheater'})
        with self.assertRaises(AccessError):
            self.env['dnd.item'].with_user(self.user_player).create({'name': 'Free loot', 'player_id': self.player.id})
        with self.assertRaises(AccessError):
            self.item.with_user(self.user_player).unlink()

    def test_game_master_access(self):
        Player = self.env['dnd.player'].with_user(self.user_gm)
        new_player = Player.create({'name': 'Cora', 'max_hp': 12, 'hp': 12})
        new_player.write({'armor_class': 16, 'user_id': self.user_gm.id})
        self.other_player.with_user(self.user_gm).action_change_coins(10)
        self.assertEqual(self.other_player.coins, 10)

        Item = self.env['dnd.item'].with_user(self.user_gm)
        Item.create({'name': 'Bag of Holding', 'rarity': 'uncommon', 'player_id': new_player.id})
        self.item.with_user(self.user_gm).unlink()
        self.assertEqual(self.player.item_ids, Item)
        self.assertEqual(new_player.item_ids.name, 'Bag of Holding')
