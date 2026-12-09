# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.http import request, route
from odoo.tools.image import image_data_uri

from odoo.addons.sale.controllers.combo_configurator import SaleComboConfiguratorController
from odoo.addons.website_sale.controllers.main import WebsiteSale


class WebsiteSaleComboConfiguratorController(SaleComboConfiguratorController, WebsiteSale):
    @route(
        route="/website_sale/combo_configurator/get_data",
        type="jsonrpc",
        auth="public",
        website=True,
        readonly=True,
    )
    def website_sale_combo_configurator_get_data(self, *args, **kwargs):
        self._populate_currency_and_pricelist(kwargs)
        request.update_context(display_default_code=False)  # Hide internal product reference
        data = super().sale_combo_configurator_get_data(*args, **kwargs)
        product_tmpl_id = kwargs.get("product_tmpl_id", args[0] if args else False)
        product = self.env["product.template"].browse(product_tmpl_id).product_variant_id
        if product.minimum_quantity:
            data["minimum_qty"] = request.cart._get_remaining_minimum_qty(product)
        return data

    @route(
        route="/website_sale/combo_configurator/get_price",
        type="jsonrpc",
        auth="public",
        website=True,
        readonly=True,
    )
    def website_sale_combo_configurator_get_price(self, *args, **kwargs):
        self._populate_currency_and_pricelist(kwargs)
        return super().sale_combo_configurator_get_price(*args, **kwargs)

    def _get_combo_item_data(
        self, combo, combo_item, selected_combo_item, date, currency, pricelist, **kwargs
    ):
        data = super()._get_combo_item_data(
            combo, combo_item, selected_combo_item, date, currency, pricelist, **kwargs
        )
        # To sell a product type 'combo', one doesn't need to publish all combo choices. This causes
        # an issue when public users access the image of each choice via the /web/image route. To
        # bypass this access check, we send the raw image URL if the product is inaccessible to the
        # current user.
        if not combo_item.product_id.sudo(False).has_access("read") and (
            combo_item_image := combo_item.product_id.image_256
        ):
            data["product"]["image_src"] = image_data_uri(combo_item_image)
        return data
