# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.http import request


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_template_render_cache(self, name):
        # the shop, by category and language (see _get_render_cache_key)
        if name == 'website_sale.products':
            return True
        # the visitor's cart and wishlist
        if name in ('website_sale.header_cart_link', 'website_sale.header_wishlist_link', 'website_sale.wishlist_button'):
            return False
        return super()._get_template_render_cache(name)

    def _get_render_cache_key(self, name, values):
        key = super()._get_render_cache_key(name, values)
        if key is None or not request:
            return key
        if name != 'website_sale.products':
            # the pricelist selector of the header (frontend only)
            if hasattr(request, 'pricelist') and self.env['res.groups']._is_feature_enabled('product.group_product_pricelist'):
                return (*key, request.pricelist.id)
            return key
        # the path gives the category and the page, the context the language;
        # no search, filter nor sorting (in the query string, or posted by
        # /shop/reload)
        if request.httprequest.method != 'GET' or request.httprequest.query_string:
            return None
        # the prices
        return (*key, request.pricelist.id, request.fiscal_position.id)
