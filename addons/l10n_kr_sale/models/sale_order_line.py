# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _l10n_kr_has_uninvoiced_supply_up_to(self, supply_date):
        """Return whether some of the supplies made up to `supply_date` are not invoiced yet."""
        return False
