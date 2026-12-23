# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestDndTour(HttpCase):

    def test_dnd_player_tour(self):
        user = new_test_user(self.env, login='dnd_tour_player', groups='dnd.group_dnd_player')
        player = self.env['dnd.player'].create({
            'name': 'Aria',
            'user_id': user.id,
            'race': 'elf',
            'character_class': 'ranger',
            'armor_class': 14,
            'max_hp': 30,
            'hp': 20,
            'coins': 50,
        })
        self.env['dnd.player'].create({'name': 'Borin', 'max_hp': 40, 'hp': 40})
        self.env['dnd.item'].create({
            'name': 'Vorpal Sword',
            'category': 'sword',
            'rarity': 'legendary',
            'player_id': player.id,
        })
        self.start_tour('/dnd', 'dnd_player_tour', login='dnd_tour_player')
        self.assertRecordValues(player, [{'coins': 0, 'hp': 30}])
