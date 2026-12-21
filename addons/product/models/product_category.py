# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.models import Query
from odoo.tools import SQL


class ProductCategory(models.Model):
    _name = 'product.category'
    _inherit = ['mail.thread']
    _description = "Product Category"
    _parent_name = "parent_id"
    _parent_store = True
    _order = 'parent_path'  # Make sure the deeper categories are last, so that pricelist rules
    # targeting deeper rules take precedence over more global one (thanks to the descending order)
    # on categ_id field. It's more efficient than using the display_name which is quite complex,
    # even with the compute_sql support.

    name = fields.Char('Name', index='trigram', required=True, translate=True)
    display_name = fields.Char(
        compute="_compute_display_name",
        compute_sql='_compute_sql_display_name',
        recursive=True,
        compute_sudo=True,
    )
    parent_id = fields.Many2one('product.category', 'Parent Category', index=True, ondelete='cascade')
    parent_path = fields.Char(index=True)
    child_id = fields.One2many('product.category', 'parent_id', 'Child Categories')
    product_count = fields.Integer(
        '# Products', compute='_compute_product_count',
        help="The number of products under this category (Does not consider the children categories)")
    product_properties_definition = fields.PropertiesDefinition('Product Properties')
    company_id = fields.Many2one(comodel_name='res.company', tracking=True)

    # === COMPUTE METHODS === #

    @api.depends('name', 'parent_id.display_name')
    @api.depends_context('lang', 'hierarchical_naming')
    def _compute_display_name(self):
        hierarchical = self.env.context.get('hierarchical_naming', True)
        for category in self:
            if hierarchical and category.parent_id:
                category.display_name = '%s / %s' % (category.parent_id.display_name, category.name)
            else:
                category.display_name = category.name

    def _compute_sql_display_name(self, table):
        model = table._model
        alias = Query.make_alias(self._table, 'ancestor')
        ancestor = Query(model, alias).table
        return SQL(
            """(
                SELECT string_agg(%(ancestor_name)s, ' / ' ORDER BY path.ord)
                  FROM unnest(string_to_array(rtrim(%(parent_path)s, '/'), '/'))
                       WITH ORDINALITY AS path(ancestor_id, ord)
                  JOIN %(ancestor_table)s AS %(ancestor_alias)s
                    ON %(ancestor_id)s = path.ancestor_id::int
            )""",
            ancestor_name=ancestor['name'],
            ancestor_id=ancestor['id'],
            parent_path=table['parent_path'],
            ancestor_table=SQL.identifier(self._table),
            ancestor_alias=SQL.identifier(alias),
        )

    @api.model
    def _search_display_name(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            return NotImplemented
        if self.env.context.get('import_file'):
            display_name = next(iter(value))
            candidates = self.search([('name', '=', display_name.split(' / ')[-1])])
            return [('id', 'in', candidates.filtered(lambda c: c.display_name == display_name).ids)]
        return [
            '|',
            ('name', operator, value),
            ('id', 'child_of', self.search([('name', operator, value)]).ids),
        ]

    def _compute_product_count(self):
        read_group_res = self.env['product.template']._read_group([('categ_id', 'child_of', self.ids)], ['categ_id'], ['__count'])
        group_data = {categ.id: count for categ, count in read_group_res}
        for categ in self:
            product_count = 0
            for sub_categ_id in categ.search([('id', 'child_of', categ.ids)]).ids:
                product_count += group_data.get(sub_categ_id, 0)
            categ.product_count = product_count

    # === CONSTRAINT METHODS === #

    @api.constrains('company_id')
    def _check_company_id(self):
        for company, categories in self.grouped('company_id').items():
            if not company:
                # Shared categories can be set on any product
                continue

            invalid_products = self.env['product.template'].sudo().search([
                ('company_id', '!=', company.id),
                ('categ_id', 'in', categories.ids),
            ])
            if invalid_products:
                if len(categories) > 1:
                    raise ValidationError(self.env._(
                        "You cannot change the company of %(categories)s as they hold products"
                        " shared between companies or belonging to other companies.",
                        categories=', '.join(categories.mapped('display_name')),
                    ))
                raise ValidationError(self.env._(
                    "You cannot change the company of %(category)s as it holds products shared"
                    " between companies or belonging to other companies.",
                    category=categories.display_name,
                ))

    # === CRUD METHODS === #

    @api.model
    def name_create(self, name):
        category = self.create({'name': name})
        return category.id, category.display_name
