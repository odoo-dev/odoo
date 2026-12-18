# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models

BLOG_CACHED_TEMPLATES = ('website_blog.blog_post_short', 'website_blog.blog_post_complete')


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the blogs and their posts, for the public user (see _get_render_cache_key)
        if name in BLOG_CACHED_TEMPLATES:
            return True
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if name in BLOG_CACHED_TEMPLATES:
            return self._get_public_render_cache_key(key)
        return key
