# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import http
from odoo.http import request


class DndController(http.Controller):

    @http.route('/dnd', type='http', auth='user')
    def dnd_app(self, **kwargs):
        user = request.env.user
        if not user.has_group('dnd.group_dnd_player'):
            return request.redirect('/odoo')
        own_player = request.env['dnd.player'].sudo().search([('user_id', '=', user.id)], limit=1)
        return request.render('dnd.dnd_app_index', {
            'session_info': request.env['ir.http'].session_info(),
            'dnd_info': {
                'is_game_master': user.has_group('dnd.group_dnd_game_master'),
                'own_player_id': own_player.id or False,
            },
        })
