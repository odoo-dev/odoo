# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestViewHierarchy(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website_1 = cls.env['website'].create({'name': 'Website 1'})
        cls.website_2 = cls.env['website'].create({'name': 'Website 2'})
        cls.root_generic = cls.env['ir.ui.view'].create({
            'name': 'Root View',
            'key': 'website.test_hierarchy_root',
            'type': 'qweb',
            'arch': '<t t-name="website.test_hierarchy_root"><div/></t>',
        })
        cls.child_generic = cls.env['ir.ui.view'].create({
            'name': 'Child Generic',
            'key': 'website.test_hierarchy_child',
            'type': 'qweb',
            'inherit_id': cls.root_generic.id,
            'arch': '<xpath expr="//div" position="inside"><span/></xpath>',
        })
        cls.grandchild_inactive = cls.env['ir.ui.view'].create({
            'name': 'Grandchild Inactive',
            'key': 'website.test_hierarchy_grandchild',
            'type': 'qweb',
            'inherit_id': cls.child_generic.id,
            'active': False,
            'arch': '<xpath expr="//span" position="inside"><b/></xpath>',
        })
        cls.root_sibling_w1 = cls.env['ir.ui.view'].create({
            'name': 'Root View',
            'key': 'website.test_hierarchy_root',
            'website_id': cls.website_1.id,
            'type': 'qweb',
            'arch': '<t t-name="website.test_hierarchy_root"><div class="w1"/></t>',
        })
        cls.child_w1 = cls.env['ir.ui.view'].create({
            'name': 'Child Generic',
            'key': 'website.test_hierarchy_child',
            'website_id': cls.website_1.id,
            'inherit_id': cls.root_sibling_w1.id,
            'type': 'qweb',
            'arch': '<xpath expr="//div" position="inside"><span class="w1"/></xpath>',
        })

    def test_action_open_view_hierarchy(self):
        action = self.child_generic.action_open_view_hierarchy()
        self.assertEqual(action['res_model'], 'ir.ui.view')
        self.assertEqual(action['view_mode'], 'hierarchy,list,form')
        self.assertEqual(action['context']['hierarchy_active_id'], self.child_generic.id)
        self.assertFalse(action['context']['active_test'])
        self.assertEqual(action['context']['search_default_active'], 1)

        hierarchy_view = self.env.ref('website.view_view_hierarchy')
        self.assertEqual(action['views'][0], (hierarchy_view.id, 'hierarchy'))

        result = self.env['ir.ui.view'].with_context(active_test=False).hierarchy_read(
            action['domain'],
            {'name': {}, 'key': {}, 'active': {}},
            'inherit_id',
        )
        self.assertEqual(
            {rec['id'] for rec in result['records']},
            {
                self.root_generic.id,
                self.child_generic.id,
                self.grandchild_inactive.id,
                self.root_sibling_w1.id,
                self.child_w1.id,
            },
        )

        # Opening from an inactive view omits search_default_active so it stays visible.
        inactive_action = self.grandchild_inactive.action_open_view_hierarchy()
        self.assertEqual(inactive_action['context']['hierarchy_active_id'], self.grandchild_inactive.id)
        self.assertNotIn('search_default_active', inactive_action['context'])

    def test_hierarchy_read_cow_website_filter(self):
        generic_only = self.env['ir.ui.view'].create({
            'name': 'Generic Only Child',
            'key': 'website.test_hierarchy_generic_only',
            'type': 'qweb',
            'inherit_id': self.root_generic.id,
            'arch': '<xpath expr="//div" position="inside"><em/></xpath>',
        })
        # Same name as generic_only, different key: must NOT hide generic_only.
        same_name_other_key_w1 = self.env['ir.ui.view'].create({
            'name': 'Generic Only Child',
            'key': 'website.test_hierarchy_other_key_w1',
            'website_id': self.website_1.id,
            'type': 'qweb',
            'inherit_id': self.root_sibling_w1.id,
            'arch': '<xpath expr="//div" position="inside"><u/></xpath>',
        })
        child_w2 = self.env['ir.ui.view'].create({
            'name': 'Child Website 2',
            'key': 'website.test_hierarchy_child_w2',
            'website_id': self.website_2.id,
            'type': 'qweb',
            'inherit_id': self.root_generic.id,
            'arch': '<xpath expr="//div" position="inside"><i/></xpath>',
        })
        inactive_override_w1 = self.env['ir.ui.view'].create({
            'name': 'Generic Only Child',
            'key': 'website.test_hierarchy_generic_only',
            'website_id': self.website_1.id,
            'type': 'qweb',
            'active': False,
            'inherit_id': self.root_sibling_w1.id,
            'arch': '<xpath expr="//div" position="inside"><em class="w1"/></xpath>',
        })
        action = self.root_generic.action_open_view_hierarchy()

        # Active-only domain: active W1 overrides hide matching generic views by key,
        # while inactive_override_w1 and same_name_other_key_w1 do NOT hide generic_only.
        active_domain = ['&', ('active', '=', True), *action['domain']]
        res_active = self.env['ir.ui.view'].with_context(
            active_test=False,
            hierarchy_website_id=self.website_1.id,
        ).hierarchy_read(active_domain, {'name': {}, 'key': {}, 'website_id': {}}, 'inherit_id')
        self.assertEqual(
            {rec['id'] for rec in res_active['records']},
            {self.root_sibling_w1.id, self.child_w1.id, generic_only.id, same_name_other_key_w1.id},
        )
        self.assertNotIn(child_w2.id, {rec['id'] for rec in res_active['records']})

        # Including inactive views: inactive_override_w1 is returned and hides generic_only.
        res_all = self.env['ir.ui.view'].with_context(
            active_test=False,
            hierarchy_website_id=self.website_1.id,
        ).hierarchy_read(action['domain'], {'name': {}, 'key': {}, 'website_id': {}}, 'inherit_id')
        self.assertEqual(
            {rec['id'] for rec in res_all['records']},
            {
                self.root_sibling_w1.id,
                self.child_w1.id,
                self.grandchild_inactive.id,
                inactive_override_w1.id,
                same_name_other_key_w1.id,
            },
        )
