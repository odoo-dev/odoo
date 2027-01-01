# Part of Odoo. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import TransactionCase
from odoo.tools import config

from odoo.addons.base.models import ir_ui_view


class TestViewHistory(TransactionCase):
    def _clear_arch_history(self, view):
        self.env.cr.execute("UPDATE ir_ui_view SET revision_history = NULL WHERE id = %s", [view.id])
        view.invalidate_recordset(['revision_history'])

    def test_architecture_revisions(self):
        admin = self.env.ref('base.user_admin')
        view = self.env['ir.ui.view'].with_user(admin).create({
            'name': 'Test versioned view',
            'model': 'res.partner',
            'arch_base': '<form>\n    <field name="name"/>\n</form>',
        })
        original_arch = view.arch_base
        original_id = view.get_history_revisions()[0]['revision_id']
        view.with_env(self.env).write({'arch_base': '<form>\n    <field name="email"/>\n</form>'})
        view.write({'arch_base': '<form>\n    <field name="phone"/>\n</form>'})
        latest_arch = view.arch_base
        view.write({'arch_base': latest_arch, 'name': 'Renamed view'})

        revisions = view.get_history_revisions()
        self.assertEqual(len(revisions), 3)
        self.assertEqual(revisions[-1]['create_uid'], admin.id)
        revision = view.get_history_revision(original_id)
        self.assertEqual(revision['content'], original_arch)
        self.assertEqual(view.revision_history_get_content_at_revision('arch_db', original_id), original_arch)
        self.assertIn('-    <field name="name"', revision['diff'])
        self.assertIn('+    <field name="phone"', revision['diff'])

        view.restore_history_revision(original_id, revision['content'])
        self.assertEqual(view.arch_base, original_arch)
        replaced_id = view.get_history_revisions()[1]['revision_id']
        self.assertEqual(view.get_history_revision(replaced_id)['content'], latest_arch)
        self.assertEqual(len(view.copy().get_history_revisions()), 1)

        # Patches cannot be applied on a content that was changed in SQL (e.g. by an upgrade script).
        view.flush_recordset()
        self.env.cr.execute(
            "UPDATE ir_ui_view SET arch_db = jsonb_build_object('en_US', %s), arch_prev = NULL WHERE id = %s",
            ['<form>\n    <group/>\n    <field name="name"/>\n</form>', view.id],
        )
        view.invalidate_recordset()
        self.assertEqual(len(view.get_history_revisions()), 1)
        with self.assertRaises(UserError):
            view.restore_history_revision(original_id, original_arch)

    def test_previous_and_file_architecture(self):
        view = self.env.ref('base.view_view_custom_form')
        file_arch = view.with_context(read_arch_from_file=True, lang=None).arch
        view.write({'arch_base': '<form><field name="arch"/></form>'})
        modified_arch = view.arch_base
        legacy_arch = '<form><field name="ref_id"/></form>'
        # Simulate a view edited before the revision history was introduced.
        self._clear_arch_history(view)
        view.arch_prev = legacy_arch

        _current, previous, file_version = view.get_history_revisions()
        self.assertEqual(view.get_history_revision(previous['revision_id'])['content'], legacy_arch)
        self.assertEqual(view.get_history_revision(file_version['revision_id'])['content'], file_arch)
        view.write({'arch_base': modified_arch})
        _current, previous, file_version = view.get_history_revisions()
        view.restore_history_revision(file_version['revision_id'], file_arch)
        self.assertEqual(view.arch_base, file_arch)
        self.assertFalse(view.arch_updated)
        replaced_id = view.get_history_revisions()[1]['revision_id']
        self.assertEqual(view.get_history_revision(replaced_id)['content'], modified_arch)
        self.assertEqual(view.get_history_revision(previous['revision_id'])['content'], legacy_arch)

    def test_file_revision_changes(self):
        view = self.env.ref('base.view_view_custom_form')
        view.write({'arch_base': '<form><field name="arch"/></form>'})
        saved_arch = view.arch_db

        with patch.object(ir_ui_view, 'get_view_arch_from_file', return_value='<form><field name="ref_id"/></form>') as get_file_arch:
            file_revision_id = view.get_history_revisions()[-1]['revision_id']
            preview = view.get_history_revision(file_revision_id)['content']
            get_file_arch.return_value = '<form><field name="user_id"/></form>'
            view.invalidate_recordset(['arch', 'arch_base'])

            with self.assertRaises(UserError):
                view.restore_history_revision(file_revision_id, preview)
            self.assertEqual(view.arch_db, saved_arch)

            view.arch_updated = False
            with patch.dict(config.options.maps[0], {'dev_mode': ['xml']}):
                view.invalidate_recordset(['arch', 'arch_base'])
                current, saved, *_other = view.get_history_revisions()
                self.assertEqual(current['revision_id'], file_revision_id)
                self.assertEqual(view.get_history_revision(file_revision_id), {'content': view.arch_base, 'diff': ''})
                self.assertEqual(view.get_history_revision(saved['revision_id'])['content'], saved_arch)

    def test_invalid_file(self):
        view = self.env.ref('base.view_view_custom_form')
        original_arch = view.arch_db
        view.write({'arch_base': '<form><field name="arch"/></form>'})

        errors = [etree.XMLSyntaxError('Premature end of data', 1, 1, 1), ValueError('External ID not found'), TypeError('unsupported operand')]
        for error in errors:
            with self.subTest(error=error), patch.object(ir_ui_view, 'get_view_arch_from_file', side_effect=error):
                view.invalidate_recordset(['arch', 'arch_base'])
                current, original, *_other = view.get_history_revisions()
                self.assertEqual(view.get_history_revision(current['revision_id'])['content'], view.arch_db)
                self.assertEqual(view.get_history_revision(original['revision_id'])['content'], original_arch)

    def test_unmodified_view(self):
        arch = '<form>\n    <field name="name"/>\n</form>'
        view = self.env['ir.ui.view'].create({
            'name': 'Test unmodified view',
            'model': 'res.partner',
            'arch': f'<?xml version="1.0"?>\n{arch}\n            ',
        })
        self._clear_arch_history(view)
        self.assertNotEqual(view.arch_prev, view.arch_db)
        self.assertEqual(len(view.get_history_revisions()), 1)
        view.write({'arch_base': arch})
        self.assertEqual(len(view.get_history_revisions()), 1)

    def test_revision_limit(self):
        view = self.env['ir.ui.view'].create({
            'name': 'Test limited view',
            'model': 'res.partner',
            'arch_base': '<form/>',
        })
        with patch.object(type(view), '_revision_history_size_limit', 2):
            for index in range(4):
                view.write({'arch_base': f'<form string="{index}"/>'})
            contents = [
                view.get_history_revision(revision['revision_id'])['content']
                for revision in view.get_history_revisions()
            ]
        self.assertEqual(contents, ['<form string="3"/>', '<form string="2"/>', '<form string="1"/>'])

    def test_restore_translations(self):
        self.env['res.lang']._activate_lang('fr_FR')
        view = self.env['ir.ui.view'].create({
            'name': 'Test translated view',
            'type': 'qweb',
            'arch_base': '<div><p>Hello world</p><p>Goodbye</p></div>',
        })
        view._update_field_translations('arch_db', {
            'fr_FR': {'Hello world': 'Bonjour le monde', 'Goodbye': 'Adieu'},
        })
        # An edit made in another language is not a previous version of the source.
        view.with_context(lang='fr_FR').arch_db = '<div><p>Bonjour le monde !</p><p>Adieu</p></div>'
        view.with_context(lang='fr_FR').arch_db = '<div><p>Bonjour le monde</p><p>Adieu</p></div>'
        self.assertEqual(len(view.get_history_revisions()), 1)
        original_arch = view.arch_base
        original_id = view.get_history_revisions()[0]['revision_id']
        view.write({'arch_base': '<div><p>Goodbye</p></div>'})
        view._update_field_translations('arch_db', {'fr_FR': {'Goodbye': 'Au revoir'}})
        self.assertEqual(len(view.get_history_revisions()), 2)

        for lang in ('en_US', 'fr_FR'):
            content = view.with_context(lang=lang).get_history_revision(original_id)['content']
            self.assertEqual(content, original_arch)
        view.with_context(lang='fr_FR').restore_history_revision(original_id, original_arch)
        self.assertEqual(view.with_context(lang='en_US').arch_db, original_arch)
        self.assertEqual(
            view.with_context(lang='fr_FR').arch_db,
            '<div><p>Bonjour le monde</p><p>Au revoir</p></div>',
        )
        self.assertEqual(len(view.get_history_revisions()), 3)

        # Translations of languages deactivated since then are ignored.
        view.write({'arch_base': '<div><p>Goodbye</p></div>'})
        self.env['res.lang'].search([('code', '=', 'fr_FR')]).active = False
        view.restore_history_revision(original_id, original_arch)
        self.assertEqual(view.arch_base, original_arch)
