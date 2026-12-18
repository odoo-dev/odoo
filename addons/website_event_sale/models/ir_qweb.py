# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if key is None or not self._is_event_cached_template(name):
            return key
        # the prices of the tickets
        return (*key, request.pricelist.id, request.fiscal_position.id)
