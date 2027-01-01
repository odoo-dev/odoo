# Part of Odoo. See LICENSE file for full copyright and licensing details.

from contextlib import suppress

from lxml import etree

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import ParsedTranslation, serialize_xml

from .diff_utils import apply_text_patch, generate_text_patch, generate_text_unified_diff
from .revision_mixin import RevisionMixin


# Version of the source file, which is not stored as a revision
FILE_REVISION_ID = -1


class IrUiView(models.Model):
    _name = 'ir.ui.view'
    _inherit = ['ir.ui.view', 'revision.mixin']

    @api.model
    def _get_versioned_fields(self):
        return ['arch_db']

    def _with_history_context(self):
        # Follow the language the view is authored in. `check_translations` gives access to the
        # latest structure when the synchronization of that language has been delayed.
        return self.with_context(lang=self._get_base_lang(), edit_translations=False, check_translations=True)

    def write(self, vals):
        if 'arch_db' in vals:
            for record in self:
                view = record._with_history_context()
                if not view._get_valid_revisions('arch_db', view.arch_db) and (entries := view._get_arch_history_entries()):
                    # Keep arch_prev before it is overwritten. Write directly past ir.ui.view.write
                    # to avoid recursing into arch_prev/XML checks.
                    super(RevisionMixin, view).write({'revision_history': {'arch_db': entries}})
        return super().write(vals)

    def _get_arch_history_entries(self):
        entries = self._get_valid_revisions('arch_db', self.arch_db)
        if not entries and (arch_prev := self._get_previous_arch()):
            # Only arch_prev is known for the edits made before the history was recorded.
            return [{
                'revision_id': 1,
                'patch': generate_text_patch(self.arch_db, arch_prev),
                'checksum': self._get_content_checksum(self.arch_db),
            }]
        return entries

    def _get_previous_arch(self):
        # Older copies can have a stringified translations dict in arch_prev.
        with suppress(etree.XMLSyntaxError, ValueError):
            if self.arch_db and self.arch_prev:
                # arch_prev can hold raw file content, whereas xml_translate serializes arch_db.
                arch_prev = serialize_xml(etree.fromstring(self.arch_prev, parser=etree.XMLParser(resolve_entities=False)))
                if arch_prev != self.arch_db and not self._is_translated_arch(arch_prev):
                    return arch_prev
        return False

    def _is_translated_arch(self, arch):
        """Return whether ``arch`` may be a translation of the view rather than another version.

        ``arch_prev`` is saved in the language of the user who edited the view.
        """
        field = self._fields['arch_db']
        lang = self.env.lang or 'en_US'
        translations = self._get_stored_translations('arch_db').extract_term_translations(self.env, field, lang)
        if not translations:
            return False
        source, other = ParsedTranslation(field, self.arch_db), ParsedTranslation(field, arch)
        translated_terms = {value for terms in translations.values() for value in terms.values()}
        return source.structure == other.structure or not translated_terms.isdisjoint(set(other.terms) - set(source.terms))

    def _get_file_arch(self):
        if self.arch_fs:
            # An unusable file must not make the saved versions unreachable.
            with suppress(etree.XMLSyntaxError, ValueError, TypeError, AttributeError):
                return self.with_context(read_arch_from_file=True).arch
        return False

    def _format_arch_revision(self, revision_id, metadata):
        if not metadata.get('create_date'):
            return {'revision_id': revision_id, 'label': self.env._('Earlier version')}
        return {
            'revision_id': revision_id,
            'create_date': metadata['create_date'],
            'create_uid': metadata['create_uid'],
            'create_user_name': metadata['create_user_name'] or self.env._('Deleted user'),
        }

    @api.readonly
    def get_history_revisions(self):
        self.ensure_one()
        self.check_access('read')
        view = self._with_history_context()
        entries = view._get_arch_history_entries()
        initial = {
            'create_date': view.create_date.isoformat(),
            'create_uid': view.create_uid.id,
            'create_user_name': view.create_uid.name,
        } if view.create_date else {}
        # Each entry holds the metadata of the edit replacing the previous version,
        # so shift metadata by one to match each version with its own author/date.
        revision_ids = [entries[0]['revision_id'] + 1 if entries else 1, *(entry['revision_id'] for entry in entries)]
        if revision_ids[-1] != 1 or (entries and not entries[-1].get('create_date')):
            initial = {}
        revisions = [view._format_arch_revision(*version) for version in zip(revision_ids, [*entries, initial])]
        revisions[0]['label'] = self.env._('Current version')
        file_arch = view._get_file_arch()
        if file_arch and file_arch != view.arch_db:
            if view.arch == file_arch:
                revisions[0]['label'] = self.env._('Saved version')
                revisions.insert(0, {'revision_id': FILE_REVISION_ID, 'label': self.env._('Current version')})
            else:
                revisions.append({'revision_id': FILE_REVISION_ID, 'label': self.env._('File version')})
        return revisions

    def _get_arch_revision_content(self, revision_id):
        if revision_id == FILE_REVISION_ID:
            if arch := self._get_file_arch():
                return arch
        else:
            arch = self.arch_db or ''
            entries = self._get_arch_history_entries()
            if revision_id == (entries[0]['revision_id'] + 1 if entries else 1):
                return arch
            for entry in entries:
                arch = apply_text_patch(arch, entry['patch'])
                if entry['revision_id'] == revision_id:
                    return arch
        raise UserError(self.env._('This view version is no longer available.'))

    @api.readonly
    def get_history_revision(self, revision_id):
        self.ensure_one()
        self.check_access('read')
        view = self._with_history_context()
        arch = view._get_arch_revision_content(revision_id)
        diff = generate_text_unified_diff(
            view.arch or '',
            arch,
            fromfile=self.env._('Selected version'),
            tofile=self.env._('Current version'),
        )
        return {'content': arch, 'diff': diff}

    def restore_history_revision(self, revision_id, expected_arch):
        self.ensure_one()
        self.check_access('write')
        view = self._with_history_context()
        arch = view._get_arch_revision_content(revision_id)
        if arch != expected_arch:
            raise UserError(self.env._('This view version changed. Reopen the history to preview it again.'))
        if revision_id == FILE_REVISION_ID:
            view.reset_arch('hard')
        else:
            installed_langs = self.env['res.lang']._get_active_by('code')
            translations = {}
            # Each entry holds the translations lost by its edit, the closest to the restored version prevails.
            for entry in view._get_arch_history_entries():
                if entry['revision_id'] < revision_id:
                    break
                for lang, terms in entry.get('translations', {}).items():
                    if lang in installed_langs:
                        translations.setdefault(lang, {}).update(terms)
            view.write({'arch': arch})
            if translations:
                # Terms that are still translated keep their latest translation.
                view.with_context(no_save_prev=True, no_cow=True).arch_db = view._get_stored_translations('arch_db').translated(
                    view.env, view._fields['arch_db'], view.env.lang, translations, overwrite=False,
                )
        return {'clear_cache': 'get_views'}
