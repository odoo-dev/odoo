# Part of Odoo. See LICENSE file for full copyright and licensing details.
from contextlib import contextmanager
from datetime import datetime, timedelta

from odoo.exceptions import AccessError, ValidationError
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

    def _generate(self, **kwargs):
        return self.env['res.users.apikeys'].with_user(self.user)._generate('rpc', 'test', self.tomorrow, **kwargs)

    def _get_apikey(self, key):
        apikey_id, _uid = self.env['res.users.apikeys']._authenticate_key(scope='rpc', key=key)
        return self.env['res.users.apikeys'].browse(apikey_id)

    def _restriction(self, model_name, operation, domain):
        return {
            'name': f"restriction on {model_name}",
            'model_id': self.env['ir.model']._get_id(model_name),
            'operation': operation,
            'domain': domain,
        }

    @contextmanager
    def _authenticate(self, key):
        """ Simulate a request authenticated with the given key, and return its environment. """
        transaction = self.env.transaction
        apikey_id, uid = self.env['res.users.apikeys']._authenticate_key(scope='rpc', key=key)
        transaction.set_apikey(apikey_id, uid)
        try:
            yield self.env(user=uid)
        finally:
            transaction.apikey = None
            for env in transaction.envs:
                env.__dict__.pop('_access_cache', None)
                env.__dict__.pop('_field_access_memo', None)

    def test_no_restriction(self):
        key = self._generate()
        with self._authenticate(key) as env:
            self.assertTrue(env.user.has_group('base.group_system'))
            self.assertEqual(env['res.partner'].search([('id', 'in', self.partners.ids)]), self.partners)
            self.assertTrue(env['ir.model'].search([], limit=1))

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
            self.env['res.users.apikeys'].with_user(user)._generate(
                'rpc', 'test', self.tomorrow, group_ids=self.env.ref('base.group_system').ids)

    def test_restrictions(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', 'in', ('Alpha', 'Child'))]"),
        ])
        self.assertEqual(len(self._get_apikey(key).ir_access_ids), 1)

        with self._authenticate(key) as env:
            alpha, beta, child, _gamma = self.partners.with_env(env)
            self.assertEqual(env['res.partner'].search([('id', 'in', self.partners.ids)]), alpha | child)
            self.assertEqual(env['res.partner'].search_count([('id', 'in', self.partners.ids)]), 2)
            self.assertTrue(alpha.has_access('read'))
            self.assertFalse(beta.has_access('read'))
            self.assertEqual((alpha + beta)._filtered_access('read'), alpha)
            with self.assertRaises(AccessError):
                beta.check_access('read')
            with self.assertRaises(AccessError):
                beta.read(['name'])
            # inaccessible x2many values are hidden
            self.assertFalse(alpha.child_ids)
            # the restriction only applies to read
            self.assertTrue(beta.has_access('write'))
            # the 'access' operator also takes the restriction into account
            self.assertEqual(
                env['res.partner'].search([('id', 'in', self.partners.ids), ('parent_id', 'access', 'read')]),
                env['res.partner'],
            )

        # the user is not restricted without the key
        Partner = self.env['res.partner'].with_user(self.user)
        self.assertEqual(Partner.search([('id', 'in', self.partners.ids)]), self.partners)
        self.assertEqual(self.alpha.with_user(self.user).child_ids, self.gamma)

    def test_restrictions_attachments(self):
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

    def test_restrictions_inherits(self):
        # res.users inherits res.partner: restrictions on partners apply to users
        user_partner = self.user.partner_id
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', f"[('id', '!=', {user_partner.id})]"),
        ])
        with self._authenticate(key) as env:
            self.assertFalse(self.user.with_env(env).has_access('read'))
            self.assertFalse(env['res.users'].search([('id', '=', self.user.id)]))

    def test_restrictions_are_restrictions(self):
        # the group is ignored when generating the key
        group = self.env.ref('base.group_user')
        key = self._generate(access_vals_list=[
            {**self._restriction('res.partner', 'r', "[]"), 'group_id': group.id},
        ])
        apikey = self._get_apikey(key)
        self.assertFalse(apikey.ir_access_ids.group_id)
        # an access of an API key cannot be a permission
        with self.assertRaises(ValidationError):
            self.env['ir.access'].create({
                **self._restriction('res.partner', 'r', "[]"), 'group_id': group.id, 'apikey_id': apikey.id,
            })

    def test_restrictions_not_global(self):
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]"),
        ])
        with self._authenticate(key):
            # another user is not restricted
            other = new_test_user(self.env, 'apikey_user_other', groups='base.group_user')
            Partner = self.env['res.partner'].with_user(other)
            self.assertEqual(Partner.search([('id', 'in', self.partners.ids)]), self.partners)

    def test_generate_inherits_restrictions(self):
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

        apikey = self._get_apikey(key)
        new_apikey = self._get_apikey(new_key)
        self.assertEqual(new_apikey.group_ids, apikey.group_ids)
        self.assertEqual(
            new_apikey.ir_access_ids.mapped(lambda a: (a.model_id, a.operation, a.domain)),
            apikey.ir_access_ids.mapped(lambda a: (a.model_id, a.operation, a.domain)),
        )

    def test_cannot_lift_restrictions(self):
        # the user is an administrator, and can modify accesses
        key = self._generate(access_vals_list=[
            self._restriction('res.partner', 'r', "[('name', '=', 'Alpha')]"),
        ])
        restriction = self._get_apikey(key).ir_access_ids
        with self._authenticate(key) as env:
            with self.assertRaises(AccessError):
                restriction.with_env(env).unlink()
            with self.assertRaises(AccessError):
                restriction.with_env(env).domain = "[]"

    def test_remove_key(self):
        key = self._generate(
            group_ids=self.env.ref('base.group_user').ids,
            access_vals_list=[self._restriction('res.partner', 'r', "[]")],
        )
        apikey = self._get_apikey(key)
        restriction = apikey.ir_access_ids
        apikey._remove()
        self.assertFalse(restriction.exists())
