# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request

SLIDES_CACHED_TEMPLATES = ('website_slides.courses_home', 'website_slides.course_main', 'website_slides.slide_main')


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the courses and their contents, for the public user (see _get_render_cache_key)
        if name in SLIDES_CACHED_TEMPLATES:
            return True
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if name not in SLIDES_CACHED_TEMPLATES:
            return key
        key = self._get_public_render_cache_key(key)
        # the answers of the quizzes of the session
        if key is not None and name == 'website_slides.slide_main' and request.session.get('slide_answer_quiz'):
            return None
        return key
