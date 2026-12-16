# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the tracks of the visitor's wishlist
        if name == 'website_event_track.event_wishlist_counter':
            return False
        return super()._get_template_render_cache(name)
