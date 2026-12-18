# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request

FORUM_CACHED_TEMPLATES = (
    'website_forum.forum_all', 'website_forum.forum_index', 'website_forum.forum_index_tags',
    'website_forum.post_description_full',
)


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the forums and their posts, for the public user (see _get_render_cache_key)
        if name in FORUM_CACHED_TEMPLATES:
            return True
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if name not in FORUM_CACHED_TEMPLATES:
            return key
        key = self._get_public_render_cache_key(key)
        # the welcome message, until the visitor closes it
        if key is not None:
            return (*key, 'forum_welcome_message' in request.cookies)
        return key
