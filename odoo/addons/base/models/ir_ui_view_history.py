# Part of Odoo. See LICENSE file for full copyright and licensing details.

from contextlib import suppress
from difflib import unified_diff

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.translate import StoredTranslations, serialize_xml, xml_translate


# Versions that are not stored as revisions
FILE_REVISION_ID = -1
CURRENT_REVISION_ID = -2
PREVIOUS_REVISION_ID = -3
ARCH_HISTORY_LIMIT = 300


class IrUiViewRevision(models.Model):
    _name = 'ir.ui.view.revision'
    _description = 'View Architecture Revision'
    _order = 'id desc'
    _allow_sudo_commands = False
    _log_access = False

    view_id = fields.Many2one('ir.ui.view', string='View', index=True, required=True, ondelete='cascade')
    # Author and date are unknown for versions saved before the history was introduced.
    author_id = fields.Many2one('res.users', string='Author', ondelete='set null')
    date = fields.Datetime()
    arch = fields.Text(
        string='Architecture', prefetch=False, translate=xml_translate,
        help="Architecture of a replaced version. It is empty for the current version, which is stored on the view.",
    )


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    @api.model_create_multi
    def create(self, vals_list):
        views = super().create(vals_list)
        self.env['ir.ui.view.revision'].sudo().create([
            {'view_id': view.id, 'author_id': view.create_uid.id, 'date': view.create_date}
            for view in views
        ])
        return views

    def write(self, vals):
        if 'arch_db' not in vals:
            return super().write(vals)

        views = self._with_arch_history_context().filtered('arch_db')
        old_archs = {view: (view.arch_db, view._get_stored_translations('arch_db')) for view in views}
        for view in views:
            view._init_arch_revisions()
        result = super().write(vals)
        for view, (old_arch, old_translations) in old_archs.items():
            if view.arch_db != old_arch:
                view._add_arch_revision(old_translations)
        return result

    def _init_arch_revisions(self):
        """ Store the known versions of a view that predates the history, as
        writing on the view replaces arch_prev.
        """
        if self._get_arch_revisions():
            return
        vals_list = [{'view_id': self.id}]
        if arch_prev := self._get_previous_arch():
            vals_list.insert(0, {'view_id': self.id, 'arch': arch_prev})
        self.env['ir.ui.view.revision'].sudo().create(vals_list)

    def _add_arch_revision(self, old_translations):
        revisions = self._get_arch_revisions()
        revisions[0].arch = old_translations
        revisions[ARCH_HISTORY_LIMIT - 1:].unlink()
        revisions.create({'view_id': self.id, 'author_id': self.write_uid.id, 'date': self.write_date})

    def _with_arch_history_context(self):
        return self.with_context(lang=None, edit_translations=False, check_translations=False)

    def _get_arch_revisions(self):
        """ Return the stored versions, newest first. The first one is the current version. """
        # Access is checked on the view. Revisions are internal to the model.
        return self.with_context(lang=None).env['ir.ui.view.revision'].sudo().search([('view_id', '=', self.id)])

    def _get_previous_arch(self):
        # Older copies can have a stringified translations dict in arch_prev.
        with suppress(etree.XMLSyntaxError, ValueError):
            if self.arch_prev and (arch_prev := self._normalize_arch(self.arch_prev)) != self.arch_db:
                return arch_prev
        return False

    def _normalize_arch(self, arch):
        # arch_prev can hold the raw file content, whereas xml_translate serializes arch_db.
        return serialize_xml(etree.fromstring(arch, parser=etree.XMLParser(resolve_entities=False)))

    def _get_file_arch(self):
        if self.arch_fs:
            # An unusable file must not make the saved versions unreachable.
            with suppress(etree.XMLSyntaxError, ValueError):
                return self.with_context(read_arch_from_file=True).arch
        return False

    @api.readonly
    def get_arch_history(self):
        self.ensure_one()
        self.check_access('read')
        view = self._with_arch_history_context()
        revisions = [view._format_arch_revision(revision) for revision in view._get_arch_revisions()]
        if not revisions:
            revisions.append({'revision_id': CURRENT_REVISION_ID})
            if view._get_previous_arch():
                revisions.append({'revision_id': PREVIOUS_REVISION_ID, 'label': self.env._('Previous version')})
        revisions[0]['label'] = self.env._('Current version')
        file_arch = view._get_file_arch()
        if file_arch and file_arch != view.arch_db:
            if view.arch_base == file_arch:
                revisions[0]['label'] = self.env._('Saved version')
                revisions.insert(0, {'revision_id': FILE_REVISION_ID, 'label': self.env._('Current version')})
            else:
                revisions.append({'revision_id': FILE_REVISION_ID, 'label': self.env._('File version')})
        return revisions

    def _format_arch_revision(self, revision):
        if not revision.date:
            return {'revision_id': revision.id, 'label': self.env._('Earlier version')}
        return {
            'revision_id': revision.id,
            'create_date': revision.date.isoformat(),
            'create_uid': revision.author_id.id,
            'create_user_name': revision.author_id.name or self.env._('Deleted user'),
        }

    def _get_arch_revision_content(self, revision_id):
        if revision_id == FILE_REVISION_ID:
            if arch := self._get_file_arch():
                return arch
        elif revision_id == CURRENT_REVISION_ID:
            return self.arch_db or ''
        elif revision_id == PREVIOUS_REVISION_ID:
            if arch := self._get_previous_arch():
                return arch
        elif revision := self._get_arch_revisions().filtered(lambda revision: revision.id == revision_id):
            return revision.arch or self.arch_db or ''
        raise UserError(self.env._('This view version is no longer available.'))

    @api.readonly
    def get_arch_revision(self, revision_id):
        self.ensure_one()
        self.check_access('read')
        view = self._with_arch_history_context()
        arch = view._get_arch_revision_content(revision_id)
        diff = unified_diff(
            arch.split('\n'),
            (view.arch_base or '').split('\n'),
            fromfile=self.env._('Selected version'),
            tofile=self.env._('Current version'),
            lineterm='',
        )
        return {'content': arch, 'diff': '\n'.join(diff)}

    def restore_arch_revision(self, revision_id, expected_arch):
        self.ensure_one()
        self.check_access('write')
        view = self._with_arch_history_context()
        arch = view._get_arch_revision_content(revision_id)
        if arch != expected_arch:
            raise UserError(self.env._('This view version changed. Reopen the history to preview it again.'))
        if revision_id == FILE_REVISION_ID:
            view.reset_arch('hard')
        else:
            replaced_arch = view.arch_db
            view.write({'arch_base': arch})
            view._restore_arch_translations(revision_id, replaced_arch)

    def _restore_arch_translations(self, revision_id, replaced_arch):
        """ Translate the terms that were missing from the replaced version. The
        other ones keep their latest translations.
        """
        revision = self._get_arch_revisions().filtered(lambda revision: revision.id == revision_id)
        translations = revision and revision._get_stored_translations('arch')
        if not translations:
            return
        field = self._fields['arch_db']
        replaced_terms = StoredTranslations._get_translation_dictionary(field, replaced_arch, {})
        self._update_field_translations('arch_db', {
            lang: {term: value for term, value in terms.items() if term not in replaced_terms}
            for lang, terms in translations.extract_term_translations(self.env, field, 'en_US').items()
        })
