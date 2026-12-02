# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSaleStockDescriptionLang(TransactionCase):
    """ The move description defaults to the product name in the customer's
    language. The transfer form must be able to recognise it as "just the
    product name", whatever the user's language, while the data and the
    customer-facing delivery slip keep the customer's language. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('fr_FR')
        cls.env.user.lang = 'en_US'
        cls.env = cls.env(context=dict(cls.env.context, lang='en_US'))
        Product = cls.env['product.product']
        cls.product_translated = Product.create({'name': 'Blue Chair', 'is_storable': True})
        cls.product_translated.with_context(lang='fr_FR').name = 'Chaise Bleue'
        # Translation that only differs slightly: easy to mistake for a duplicate line.
        cls.product_near_same = Product.create({'name': 'Desk lamp', 'is_storable': True})
        cls.product_near_same.with_context(lang='fr_FR').name = 'Desk lamp.'
        cls.product_untranslated = Product.create({'name': 'Plain Table', 'is_storable': True})
        cls.products = cls.product_translated | cls.product_near_same | cls.product_untranslated
        cls.partner_fr = cls.env['res.partner'].create({'name': 'Client FR', 'lang': 'fr_FR'})
        cls.partner_en = cls.env['res.partner'].create({'name': 'Customer EN', 'lang': 'en_US'})

    def _confirm_so(self, partner):
        so = self.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [Command.create({'product_id': p.id}) for p in self.products],
        })
        so.action_confirm()
        return so.picking_ids.move_ids.sorted(lambda m: m.product_id.id)

    def _web_read_moves(self, moves):
        return moves.web_read({
            'product_id': {'fields': {'display_name': {}}},
            'description_picking': {},
            'product_display_name_lang': {},
        })

    def test_description_customer_lang_differs_from_user_lang(self):
        moves = self._confirm_so(self.partner_fr)
        # Data is unchanged: the description stays in the customer's language.
        self.assertRecordValues(moves, [
            {'description_picking': 'Chaise Bleue', 'product_display_name_lang': 'Chaise Bleue'},
            {'description_picking': 'Desk lamp.', 'product_display_name_lang': 'Desk lamp.'},
            # Missing translation: falls back to the source name.
            {'description_picking': 'Plain Table', 'product_display_name_lang': 'Plain Table'},
        ])
        # What the transfer form receives for an English user: the product is in
        # English, and the description equals the product name in the document
        # language, which lets the widget hide it.
        for vals, english_name in zip(self._web_read_moves(moves), ['Blue Chair', 'Desk lamp', 'Plain Table']):
            self.assertEqual(vals['product_id']['display_name'], english_name)
            self.assertEqual(vals['description_picking'], vals['product_display_name_lang'])

    def test_description_same_lang_for_user_and_customer(self):
        moves = self._confirm_so(self.partner_en)
        for vals in self._web_read_moves(moves):
            self.assertEqual(vals['description_picking'], vals['product_id']['display_name'])
            self.assertEqual(vals['product_display_name_lang'], vals['product_id']['display_name'])

    def test_real_description_is_not_the_product_name(self):
        """ A real delivery description must stay distinguishable from the product name. """
        self.product_translated.description_pickingout = 'Handle with care'
        self.product_translated.with_context(lang='fr_FR').description_pickingout = 'Fragile'
        moves = self._confirm_so(self.partner_fr)
        move = moves.filtered(lambda m: m.product_id == self.product_translated)
        self.assertEqual(move.description_picking, 'Fragile')
        self.assertNotEqual(move.description_picking, move.product_display_name_lang)

    def test_delivery_slip_keeps_customer_language(self):
        """ The customer-facing report is not affected: one name, in French. """
        picking = self._confirm_so(self.partner_fr).picking_id
        html = str(self.env['ir.actions.report']._render_qweb_html('stock.report_deliveryslip', picking.ids)[0])
        self.assertEqual(html.count('Chaise Bleue'), 1)
        self.assertNotIn('Blue Chair', html)
