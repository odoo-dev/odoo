# Part of Odoo. See LICENSE file for full copyright and licensing details.

from lxml import html

from odoo.tests import new_test_user, tagged
from odoo.tests.common import HttpCase


@tagged('post_install', '-at_install')
class TestPortalText(HttpCase):

    def test_portal_text_rendering(self):
        """ The texts are displayed to the portal users, either among the cards
        or in both versions of the sidebar, unless they are hidden. """
        new_test_user(self.env, login='portal_text', groups='base.group_portal')
        card = self.env.ref('portal.portal_entry_addresses')
        card.sequence = 1
        text, hidden_text, side_text = self.env['portal.entry'].create([{
            'name': "Text",
            'category': category,
            'content': '<h2 style="color: red;">Title</h2>',
            'sequence': 2,
            'show_in_portal': show_in_portal,
        } for category, show_in_portal in [('text', True), ('text', False), ('side_contact_text', True)]])

        self.authenticate('portal_text', 'portal_text')
        page = html.fromstring(self.url_open('/my').content)
        ids = [int(el.get('data-id')) for el in page.xpath("//div[@id='portal_cards']/*")]
        self.assertEqual(ids[:2], [card.id, text.id])
        self.assertNotIn(hidden_text.id, ids)
        self.assertNotIn(side_text.id, ids)
        title = "//h2[@style='color: red;']"
        self.assertEqual(len(page.xpath(f"//div[@id='portal_cards']{title}")), 1)
        self.assertEqual(len(page.xpath(f"//div[@data-category='side_contact_text']{title}")), 1)
        self.assertEqual(len(page.xpath(f"//div[@id='accountOffCanvas']{title}")), 1)

    def test_portal_text_editor(self):
        self.start_tour(self.env['website'].get_client_action_url('/my', True), 'portal_text', login='admin')
        text = self.env['portal.entry'].search([('category', 'like', 'text')])
        self.assertRecordValues(text, [{
            'category': 'side_contact_text',
            'content': '<p>Opening hours</p>',
        }])
