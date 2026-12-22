# Part of Odoo. See LICENSE file for full copyright and licensing details.

from contextlib import suppress
from difflib import unified_diff

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.translate import serialize_xml


FILE_REVISION_ID = -1
INITIAL_REVISION_ID = 2
ARCH_HISTORY_LIMIT = 300


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    arch_history = fields.Json(
        'Architecture History', prefetch=False, readonly=True, copy=False, groups=fields.NO_ACCESS,
    )

    def _prepare_create_values(self, vals_list):
        vals_list = super()._prepare_create_values(vals_list)
        users = self.env['res.users']
        for vals in vals_list:
            vals['arch_history'] = [self._arch_revision_metadata(
                INITIAL_REVISION_ID, vals['create_date'], users.browse(vals['create_uid']),
            )]
        return vals_list

    def write(self, vals):
        if 'arch_db' not in vals:
            return super().write(vals)

        views = self._with_arch_history_context()
        old_versions = {view.id: (view.arch_db, view._get_arch_revisions()) for view in views if view.arch_db}
        result = super().write(vals)
        for view in views:
            if view.id not in old_versions:
                continue
            old_arch, revisions = old_versions[view.id]
            if view.arch_db != old_arch:
                current, *previous = revisions
                revisions = [
                    view._arch_revision_metadata(current['revision_id'] + 1, view.write_date, view.write_uid),
                    dict(current, arch=old_arch),
                    *previous,
                ]
            elif len(revisions) == 1 or view.sudo().arch_history:
                continue
            # The architecture write checked access. History is internal to the model.
            super(IrUiView, view.sudo()).write({'arch_history': revisions[:ARCH_HISTORY_LIMIT]})
        return result

    def _with_arch_history_context(self):
        return self.with_context(lang=None, edit_translations=False, check_translations=False)

    def _arch_revision_metadata(self, revision_id, date, author):
        return {
            'revision_id': revision_id,
            'create_date': fields.Datetime.to_datetime(date).isoformat() if date else False,
            'create_uid': author.id,
            'create_user_name': author.sudo().name,
        }

    def _get_arch_revisions(self):
        # The first entry describes the current arch_db. Older entries store the exact XML.
        if revisions := self.sudo().arch_history:
            return revisions
        revisions = [{'revision_id': INITIAL_REVISION_ID}]
        # Older copies can have a stringified translations dict in arch_prev.
        with suppress(etree.XMLSyntaxError, ValueError):
            if self.arch_prev and (arch_prev := self._normalize_arch(self.arch_prev)) != self.arch_db:
                revisions.append({'revision_id': 1, 'arch': arch_prev})
        return revisions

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
        revisions = view._get_arch_revisions()
        for revision in revisions:
            revision.pop('arch', None)
            if revision['revision_id'] == 1:
                revision['label'] = self.env._('Previous version')
            elif 'create_date' not in revision:
                revision['label'] = self.env._('Earlier version')
        revisions[0]['label'] = self.env._('Current version')
        file_arch = view._get_file_arch()
        if file_arch and file_arch != view.arch_db:
            if view.arch_base == file_arch:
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
            for revision in self._get_arch_revisions():
                if revision['revision_id'] == revision_id:
                    return revision.get('arch', self.arch_db) or ''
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
            view.write({'arch_base': arch})

    def get_view_info(self):
        _view_info = self._get_view_info()
        return {
            type_: {
                'display_name': display_name,
                'icon': _view_info[type_]['icon'],
                'multi_record': _view_info[type_].get('multi_record', True),
            }
            for (type_, display_name)
            in self.fields_get(['type'], ['selection'])['type']['selection']
            if type_ != 'qweb' and type_ in _view_info
        }

    def _get_view_info(self):
        return {
            'list': {'icon': 'reorder'},
            'form': {'icon': 'contact_mail', 'multi_record': False},
            'graph': {'icon': 'bar_chart'},
            'pivot': {'icon': 'oi_view-pivot'},
            'kanban': {'icon': 'oi_view-kanban'},
            'calendar': {'icon': 'calendar_today'},
            'search': {'icon': 'search'},
        }
