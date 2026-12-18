# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the session's: never in the cache of a rendered template
        if name in ('web.layout_csrf_token', 'web.csrf_token_input', 'web.frontend_session_info'):
            return False
        return super()._get_template_render_cache(name)
