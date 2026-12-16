# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_public_render_cache_key(self, key):
        key = super()._get_public_render_cache_key(key)
        # the validation of the email of the session, see email_validation_banner
        if key is not None and (request.session.get('validation_email_sent') or request.session.get('validation_email_done')):
            return None
        return key
