# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _is_event_cached_template(self, name):
        """ The events and their pages, cached for the public user. """
        return (
            name in ('website_event.index', 'website_event.event_description_full')
            or name in self.env['website.event.menu']._get_menu_view_keys()
        )

    def _get_template_render_cache(self, name):
        if self._is_event_cached_template(name):
            return True
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if key is None or not self._is_event_cached_template(name):
            return key
        key = self._get_public_render_cache_key(key)
        if key is None:
            return None
        # the country of the visitor filters the events (see the controller)
        if name == 'website_event.index' and self.env.website.is_view_active('website_event.event_location'):
            return None
        # the events of the visitor who registered ("Registered" badges,
        # unpublished events)
        visitor = self.env['ir.http']._get_visitor_from_request()
        if visitor and self.env['event.registration'].sudo().search_count([('visitor_id', '=', visitor.id)], limit=1):
            return None
        # the timezone of the visitor's browser (see website_visitor_timezone)
        return (*key, self.env['website.visitor']._get_visitor_timezone() or False)
