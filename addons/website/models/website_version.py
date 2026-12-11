# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError

VERSION_LIMIT = 100


class WebsiteVersion(models.Model):
    """ A published state of a website.

    A version does not hold the whole website. Its lines hold the state the
    resources had right before its publication changed them. The state of a
    resource at a version is so found in the first later version that changed
    it, and is the live one when there is none. This relies on the ids of the
    versions of a website following the order of their publication.
    """
    _name = 'website.version'
    _description = 'Website Version'
    _order = 'id desc'

    website_id = fields.Many2one('website', required=True, index=True, ondelete='cascade')
    name = fields.Char()
    line_ids = fields.One2many('website.version.line', 'version_id')

    @api.model_create_multi
    def create(self, vals_list):
        self.env.transaction.invalidate_ormcache('templates')
        return super().create(vals_list)

    @api.ondelete(at_uninstall=True)
    def _unlink_invalidate_overlay(self):
        self.env.transaction.invalidate_ormcache('templates')

    @api.model
    def _record(self, website, views, pages):
        """ Add the version made by publishing the draft of the given views
        and pages, with the draft of the theme and of the menu. It has to be
        called before publishing them, as the version saves their live state.
        """
        Version = self.sudo()
        vals_list = [{'website_id': website.id}]
        if not Version.search_count([('website_id', '=', website.id)], limit=1):
            # the state before the first publication can be restored too
            vals_list.insert(0, {'website_id': website.id, 'name': self.env._("Original version")})
        versions = Version.create(vals_list)
        Asset = self.env['ir.asset'].sudo().with_context(active_test=False)
        lines = self.env['website.version.line'].sudo().create([
            {'version_id': versions[-1].id, **vals}
            for vals in (
                views._website_version_capture()
                + Asset.search([('website_id', '=', website.id), ('active_draft', '!=', -1)])._website_version_capture()
                + self.env['website.assets']._website_version_capture(versions[-1])
                + website._website_version_capture()
                + pages._website_version_capture()
            )
        ])
        if not lines:
            versions.unlink()

    @api.model
    def _get_of_website(self, version_id, website_id):
        """ Return the version of the given id, if it is one of the website.
        The versions of a website must not be shown on another one, as they
        share the keys of their resources. """
        if not str(version_id or '').isdigit():
            return self.browse()
        return self.sudo().search([('id', '=', int(version_id)), ('website_id', '=', website_id)])

    def _get_lines(self):
        """ Return the lines holding the state at this version of all the
        resources changed since. """
        self.ensure_one()
        lines = self.env['website.version.line'].sudo().search([
            ('version_id.website_id', '=', self.website_id.id),
            ('version_id', '>', self.id),
        ], order='id')
        first_lines = {}
        for line in lines:
            first_lines.setdefault((line.res_model, line.res_id, line.res_url), line)
        return lines.browse(line.id for line in first_lines.values())

    @api.model
    @api.ormcache('version_id', cache='templates')
    def _get_overlay(self, version_id):
        """ Return what differs from the live website at the given version, as
        ``{model: {res_id or res_url: value}}``. """
        overlay = defaultdict(dict)
        for line in self.sudo().browse(version_id).exists()._get_lines():
            overlay[line.res_model][line.res_id or line.res_url] = line.value
        return dict(overlay)

    def restore(self):
        """ Replace the draft of the website by this version. """
        self.ensure_one()
        self.check_access('write')
        if not self.env['res.config.settings'].is_draft_preview_enabled():
            raise UserError(self.env._("Restoring a version requires the draft of the website."))
        website = self.website_id
        self.env['website'].delete_draft(website.id)
        lines_by_model = self._get_lines().grouped('res_model')
        for model, lines in lines_by_model.items():
            self.env[model].with_context(website_id=website.id)._website_version_restore(lines)

    @api.model
    def get_history(self, website_id):
        website = self.env['website'].browse(website_id)
        versions = self.search([('website_id', '=', website_id)])
        return {
            'has_draft': website._has_draft(),
            'limit': VERSION_LIMIT,
            'versions': [{
                'id': version.id,
                'name': version.name,
                'date': version.create_date,
                'author': bool(version.line_ids) and version.create_uid.read(['display_name'])[0],
                'changes': version.sudo().line_ids._get_changes(),
            } for version in versions],
        }

    @api.autovacuum
    def _gc_versions(self):
        for [website] in self._read_group([], ['website_id'], having=[('__count', '>', VERSION_LIMIT)]):
            self.search([('website_id', '=', website.id)], offset=VERSION_LIMIT).unlink()


class WebsiteVersionLine(models.Model):
    _name = 'website.version.line'
    _description = 'Website Version Line'

    version_id = fields.Many2one('website.version', required=True, index=True, ondelete='cascade')
    # A resource is a record, or is found by its URL when it has no stable record.
    res_model = fields.Char(required=True)
    res_id = fields.Integer()
    res_url = fields.Char()
    value = fields.Json()

    def _get_changes(self):
        """ Describe to the user what the publication of these lines changed. """
        changes = {}

        def add(kind, name=None, url=None):
            changes.setdefault((kind, name), {'type': kind, 'name': name, 'url': url})

        lines_by_model = self.grouped('res_model')
        View = self.env['ir.ui.view'].with_context(active_test=False)
        for view in View.browse(lines_by_model.get('ir.ui.view', self.browse()).mapped('res_id')).exists():
            while view.mode == 'extension' and view.inherit_id:
                view = view.inherit_id
            page = view.first_page_id
            if page:
                add('page', page.name, page.url)
            else:
                add('template', self.env._("Header and footer") if view.key == 'web.frontend_layout' else view.name)
        pages = self.env['website.page'].browse(lines_by_model.get('website.page', self.browse()).mapped('res_id'))
        for page in pages.exists():
            add('page', page.name, page.url)
        if 'ir.asset' in lines_by_model or 'website.assets' in lines_by_model:
            add('theme')
        if 'website' in lines_by_model:
            add('menu')
        return list(changes.values())
