# Part of Odoo. See LICENSE file for full copyright and licensing details.
from contextlib import contextmanager
from datetime import datetime, timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestApiKeysRestrictions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, 'apikey_user', groups='base.group_user,base.group_partner_manager,base.group_system')
        cls.tomorrow = datetime.now() + timedelta(days=1)
        Partner = cls.env['res.partner']
        cls.alpha = Partner.create({'name': 'Alpha'})
        cls.beta = Partner.create({'name': 'Beta'})
        cls.child = Partner.create({'name': 'Child', 'parent_id': cls.beta.id})
        cls.gamma = Partner.create({'name': 'Gamma', 'parent_id': cls.alpha.id})
        cls.partners = cls.alpha | cls.beta | cls.child | cls.gamma

    def _generate(self, user=None, **kwargs):
        Apikeys = self.env['res.users.apikeys'].with_user(user or self.user)
        return Apikeys._generate('rpc', 'test', self.tomorrow, **kwargs)

    def _get_apikey(self, key):
        apikey_id, _uid = self.env['res.users.apikeys']._authenticate_key(scope='rpc', key=key)
        return self.env['res.users.apikeys'].browse(apikey_id)

    def _restriction(self, model_name, operation, domain):
        return {'model': model_name, 'operation': operation, 'domain': domain}

    @contextmanager
    def _authenticate(self, key):
        """ Simulate a request authenticated with the given key, and return its environment. """
        Apikeys = self.env['res.users.apikeys']
        apikey_id, uid = Apikeys._authenticate_key(scope='rpc', key=key)
        Apikeys._restrict_transaction(apikey_id, uid)
        try:
            yield self.env(user=uid)
        finally:
            self.env.transaction.set_apikey(None)

    def test_no_restriction(self):
        key = self._generate()
        with self._authenticate(key) as env:
            # the key does not restrict the transaction, and shares the caches of its user
            self.assertIsNone(env._apikey_id)
            self.assertTrue(env.user.has_group('base.group_system'))
            self.assertEqual(env['res.partner'].search([('id', 'in', self.partners.ids)]), self.partners)

    def test_groups(self):
        key = self._generate(group_ids=self.env.ref('base.group_user').ids)
        self.assertEqual(self._get_apikey(key).group_ids, self.env.ref('base.group_user'))

        with self._authenticate(key) as env:
            self.assertTrue(env.user.has_group('base.group_user'))
            self.assertFalse(env.user.has_group('base.group_system'))
            self.assertFalse(env.user.has_group('base.group_partner_manager'))
            # model ir.model is only accessible to group_erp_manager
            self.assertFalse(env['ir.model'].has_access('read'))
            with self.assertRaises(AccessError):
                env['ir.model'].search([], limit=1)
            # fields restricted to other groups are not accessible
            MailServer = env['ir.mail_server']
            self.assertFalse(MailServer.has_field_access(MailServer._fields['smtp_pass'], 'read'))

        # the user is not restricted without the key
        user = self.user.with_user(self.user)
        self.assertTrue(user.has_group('base.group_system'))
        self.assertTrue(user.env['ir.model'].search([], limit=1))

    def test_groups_implied(self):
        # group_system implies group_erp_manager, which grants access to ir.model
        key = self._generate(group_ids=self.env.ref('base.group_system').ids)
        with self._authenticate(key) as env:
            self.assertTrue(env.user.has_group('base.group_erp_manager'))
            self.assertTrue(env['ir.model'].search([], limit=1))

    def test_groups_subset(self):
        user = new_test_user(self.env, 'apikey_user_2', groups='base.group_user')
        with self.assertRaises(ValidationError):
            self._generate(user, group_ids=self.env.ref('base.group_system').ids)

    def test_groups_server_action(self):
        action = self.env['ir.actions.server'].create({
            'name': 'Admin action',
            'model_id': self.env['ir.model']._get_id('res.partner'),
            'state': 'code',
            'code': "",
            'group_ids': self.env.ref('base.group_system').ids,
        })
        key = self._generate(group_ids=self.env.ref('base.group_user').ids)
        with self._authenticate(key) as env, self.assertRaises(AccessError):
            action.with_env(env).run()

    def test_restriction_search(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', 'in', ('Alpha', 'Child'))]"),
        ])
        self.assertEqual(len(self._get_apikey(key).access_ids), 1)

        with self._authenticate(key) as env:
            Partner = env['res.partner']
            self.assertEqual(Partner.search([('id', 'in', self.partners.ids)]), self.alpha | self.child)
            self.assertEqual(Partner.search_count([('id', 'in', self.partners.ids)]), 2)

        # the user is not restricted without the key
        Partner = self.env['res.partner'].with_user(self.user)
        self.assertEqual(Partner.search([('id', 'in', self.partners.ids)]), self.partners)

    def test_restriction_records(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', 'in', ('Alpha', 'Child'))]"),
        ])
        with self._authenticate(key) as env:
            alpha, beta, _child, _gamma = self.partners.with_env(env)
            self.assertTrue(alpha.has_access('read'))
            self.assertFalse(beta.has_access('read'))
            self.assertEqual((alpha + beta)._filtered_access('read'), alpha)
            with self.assertRaises(AccessError):
                beta.check_access('read')
            with self.assertRaises(AccessError):
                beta.read(['name'])
            # the restriction only applies to read
            self.assertTrue(beta.has_access('write'))

    def test_restriction_x2many(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', 'in', ('Alpha', 'Child'))]"),
        ])
        with self._authenticate(key) as env:
            # inaccessible x2many values are hidden
            self.assertFalse(self.alpha.with_env(env).child_ids)
        self.assertEqual(self.alpha.with_user(self.user).child_ids, self.gamma)

    def test_restriction_access_operator(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', 'in', ('Alpha', 'Child'))]"),
        ])
        with self._authenticate(key) as env:
            # Child is readable, but its parent Beta is not
            self.assertFalse(env['res.partner'].search([
                ('id', 'in', self.partners.ids), ('parent_id', 'access', 'read'),
            ]))

    def test_restriction_create_unlink(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'cd', "[('name', '=', 'Alpha')]"),
        ])
        with self._authenticate(key) as env:
            Partner = env['res.partner']
            self.assertTrue(Partner.create({'name': 'Alpha'}))
            with self.assertRaises(AccessError):
                Partner.create({'name': 'Delta'})
            with self.assertRaises(AccessError):
                self.beta.with_env(env).unlink()

    def test_restriction_attachments(self):
        attachments = self.env['ir.attachment'].create([
            {'name': 'alpha.txt', 'res_model': 'res.partner', 'res_id': self.alpha.id, 'raw': b'alpha'},
            {'name': 'beta.txt', 'res_model': 'res.partner', 'res_id': self.beta.id, 'raw': b'beta'},
        ])
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'ru', "[('name', '=', 'Alpha')]"),
        ])
        with self._authenticate(key) as env:
            alpha_attachment, beta_attachment = attachments.with_env(env)
            self.assertEqual(env['ir.attachment'].search([('id', 'in', attachments.ids)]), alpha_attachment)
            self.assertTrue(alpha_attachment.has_access('read'))
            self.assertFalse(beta_attachment.has_access('read'))
            self.assertTrue(alpha_attachment.has_access('write'))
            self.assertFalse(beta_attachment.has_access('write'))

    def test_restriction_inherits(self):
        # res.users inherits res.partner: restrictions on partners apply to users
        user_partner = self.user.partner_id
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', f"[('id', '!=', {user_partner.id})]"),
        ])
        with self._authenticate(key) as env:
            self.assertFalse(self.user.with_env(env).has_access('read'))
            self.assertFalse(env['res.users'].search([('id', '=', self.user.id)]))

    def test_restriction_only_applies_to_key_user(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]"),
        ])
        other = new_test_user(self.env, 'apikey_user_other', groups='base.group_user')
        with self._authenticate(key):
            Partner = self.env['res.partner'].with_user(other)
            self.assertEqual(Partner.search([('id', 'in', self.partners.ids)]), self.partners)

    def test_restriction_domain_no_code(self):
        # restriction domains are evaluated as superuser: they must not run code
        user = new_test_user(self.env, 'apikey_user_2', groups='base.group_user')
        group_system = self.env.ref('base.group_system')
        payload = f"[('id', '>', 0)] if user.write({{'group_ids': [(4, {group_system.id})]}}) else []"
        with self.assertRaises(ValidationError):
            self._generate(user, access_vals_list=[self._restriction('res.partner', 'r', payload)])
        self.assertNotIn(group_system, user.all_group_ids)
        with self.assertRaises(ValidationError):
            self._generate(user, access_vals_list=[self._restriction('res.partner', 'r', "[('id', '=', user.id)]")])

    def test_restriction_domain_own_fields(self):
        # restriction domains are evaluated as superuser: they must not depend
        # on related records the user may not read
        for domain in (
            "[('parent_id.comment', 'ilike', 'secret')]",
            "[('parent_id', 'any', [('comment', 'ilike', 'secret')])]",
            "[('child_ids', '!=', False)]",
            "[('id', 'child_of', 1)]",
            "[('display_name', '=', 'Alpha')]",
        ):
            with self.subTest(domain=domain), self.assertRaises(ValidationError):
                self._generate(access_vals_list=[self._restriction('res.partner', 'r', domain)])

    def test_restriction_domain_field_access(self):
        # fields restricted to some groups can only be used by users of these groups
        user = new_test_user(self.env, 'apikey_user_2', groups='base.group_user')
        restriction = self._restriction('ir.actions.server', 'r', "[('code', 'ilike', 'password')]")
        with self.assertRaises(ValidationError):
            self._generate(user, access_vals_list=[restriction])
        self.assertTrue(self._generate(access_vals_list=[restriction]))

    def test_restrictions_are_readonly(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]"),
        ])
        restriction = self._get_apikey(key).access_ids
        # not even an administrator can modify them, with or without the key
        with self.assertRaises(AccessError):
            restriction.with_user(self.user).unlink()
        with self._authenticate(key) as env:
            with self.assertRaises(AccessError):
                restriction.with_env(env).unlink()
            with self.assertRaises(AccessError):
                restriction.with_env(env).domain = "[]"
            with self.assertRaises(AccessError):
                env['res.users.apikeys.access'].create({
                    'apikey_id': restriction.apikey_id.id,
                    'model_id': restriction.model_id.id,
                    'operation': 'r',
                })

    def test_generate_with_key_inherits_restrictions(self):
        key = self._generate(
            group_ids=(self.env.ref('base.group_user') | self.env.ref('base.group_partner_manager')).ids,
            access_vals_list=[self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]")],
        )
        with self._authenticate(key) as env:
            new_key = env['res.users.apikeys']._generate('rpc', 'test', self.tomorrow)
            # a group outside of the key's groups is refused
            with self.assertRaises(ValidationError):
                env['res.users.apikeys']._generate(
                    'rpc', 'test', self.tomorrow, group_ids=self.env.ref('base.group_system').ids)
        self.assertSameRestrictions(self._get_apikey(new_key), self._get_apikey(key))

    def test_programmatic_generate_inherits_restrictions(self):
        # the new key inherits the restrictions of the provided key, even
        # outside of a request authenticated with that key
        self.env['ir.config_parameter'].set_bool('base.enable_programmatic_api_keys', True)
        key = self._generate(
            group_ids=self.env.ref('base.group_user').ids,
            access_vals_list=[self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]")],
        )
        Apikeys = self.env['res.users.apikeys'].with_user(self.user)
        new_key = Apikeys.generate(key, 'rpc', 'renewed', self.tomorrow)
        self.assertSameRestrictions(self._get_apikey(new_key), self._get_apikey(key))

    def assertSameRestrictions(self, apikey, expected):
        self.assertEqual(apikey.group_ids, expected.group_ids)
        self.assertEqual(
            apikey.access_ids.mapped(lambda a: (a.model_id, a.operation, a.domain)),
            expected.access_ids.mapped(lambda a: (a.model_id, a.operation, a.domain)),
        )

    def test_remove_key_deletes_restrictions(self):
        key = self._generate(
            group_ids=self.env.ref('base.group_user').ids,
            access_vals_list=[self._restriction('res.partner', 'r', "[]")],
        )
        apikey = self._get_apikey(key)
        restriction = apikey.access_ids
        apikey._remove()
        self.assertFalse(restriction.exists())

    def test_wizard(self):
        user = new_test_user(self.env, 'apikey_user_2', groups='base.group_user')
        Description = self.env['res.users.apikeys.description'].with_user(user)
        models = dict(Description.access_ids._selection_model())
        self.assertIn('res.partner', models)
        self.assertNotIn('ir.model', models)  # not readable by the user

        description = Description.create({
            'name': 'test',
            'group_ids': self.env.ref('base.group_user').ids,
            'access_ids': [Command.create(
                {'model': 'res.partner', 'for_create': False, 'for_unlink': False, 'domain': "[('name', '=', 'Alpha')]"},
            )],
        })
        self.assertEqual(
            description.access_ids._get_access_values(),
            {'model': 'res.partner', 'operation': 'ru', 'domain': "[('name', '=', 'Alpha')]"},
        )
        no_operation = description.access_ids.create({
            'description_id': description.id, 'model': 'res.partner',
            'for_create': False, 'for_read': False, 'for_write': False, 'for_unlink': False,
        })
        with self.assertRaises(UserError):
            no_operation._get_access_values()
