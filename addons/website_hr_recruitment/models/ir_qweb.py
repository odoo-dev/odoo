# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request

JOBS_CACHED_TEMPLATES = ('website_hr_recruitment.index', 'website_hr_recruitment.detail', 'website_hr_recruitment.apply')


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the jobs, for the public user (see _get_render_cache_key)
        if name in JOBS_CACHED_TEMPLATES:
            return True
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if name not in JOBS_CACHED_TEMPLATES:
            return key
        key = self._get_public_render_cache_key(key)
        # the country of the visitor filters the jobs (see the controller)
        if key is not None and name == 'website_hr_recruitment.index':
            return (*key, request.geoip.country_code or False)
        return key
