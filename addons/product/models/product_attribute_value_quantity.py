# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class ProductAttributeValueQuantity(models.Model):
    _name = 'product.attribute.value.quantity'
    _description = "Product Attribute Value Quantity"
    _order = 'product_template_attribute_value_id, id'

    name = fields.Char(string="Name", compute='_compute_name')
    product_template_attribute_value_id = fields.Many2one(
        comodel_name='product.template.attribute.value',
        string="Attribute Value",
        required=True,
        ondelete='restrict',
        index=True,
    )
    quantity = fields.Integer(string="Quantity", default=1, required=True)

    _check_positive_quantity = models.Constraint(
        'CHECK(quantity > 0)',
        'Selected attribute value quantity must be positive.',
    )

    @api.depends('product_template_attribute_value_id.display_name', 'quantity')
    @api.depends_context('lang')
    def _compute_name(self):
        for record in self:
            if record.product_template_attribute_value_id.display_name:
                record.name = f"{record.product_template_attribute_value_id.display_name} x{record.quantity}"
            else:
                record.name = f"x{record.quantity}"
