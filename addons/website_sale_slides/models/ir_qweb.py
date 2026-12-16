# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request

from odoo.addons.website_slides.models.ir_qweb import SLIDES_CACHED_TEMPLATES


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if key is None or name not in SLIDES_CACHED_TEMPLATES:
            return key
        # the prices of the courses
        return (*key, request.pricelist.id, request.fiscal_position.id)
