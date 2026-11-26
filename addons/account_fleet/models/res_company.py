# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _get_tax_deduction_prorata_regularization_fields(self):
        # EXTENDS 'account'
        return [*super()._get_tax_deduction_prorata_regularization_fields(), 'vehicle_id']
