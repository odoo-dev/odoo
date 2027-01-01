# Part of Odoo. See LICENSE file for full copyright and licensing details.

import hashlib

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.translate import ParsedTranslation

from .diff_utils import (
    apply_patch,
    apply_text_patch,
    generate_comparison,
    generate_patch,
    generate_text_patch,
    generate_unified_diff,
)


class RevisionMixin(models.AbstractModel):
    _name = 'revision.mixin'
    _description = "Revision Mixin"
    _revision_history_size_limit = 300

    revision_history = fields.Json("History data", prefetch=False, readonly=True, copy=False)

    revision_history_metadata = fields.Json(
        "History metadata", compute="_compute_metadata"
    )

    @api.model
    def _get_versioned_fields(self):
        """This method should be overriden

        :return: List[string]: A list of name of the fields to be versioned
        """
        return []

    def _with_history_context(self):
        return self

    @api.model
    def _get_content_checksum(self, content):
        return hashlib.sha256((content or "").encode()).hexdigest()[:16]

    def _get_valid_revisions(self, field_name, content):
        """Return the revisions of ``field_name`` whose patches can be applied on ``content``.

        Text patches only hold line numbers: they would silently rebuild wrong
        versions if ``content`` was changed without going through ``write``.
        """
        revisions = (self.revision_history or {}).get(field_name) or []
        if (
            revisions
            and self._fields[field_name].type != 'html'
            and revisions[0].get("checksum") != self._get_content_checksum(content)
        ):
            return []
        return revisions

    @api.depends("revision_history")
    def _compute_metadata(self):
        for rec in self:
            rec.revision_history_metadata = {
                field_name: [
                    {k: v for k, v in revision.items() if k not in ("patch", "translations", "checksum")}
                    for revision in revisions
                ]
                for field_name, revisions in rec.revision_history.items()
            } if rec.revision_history else None

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.pop('revision_history', None)
        return super().create(vals_list)

    def write(self, vals):
        rec_db_contents = {}
        rec_db_translations = {}
        vals.pop('revision_history', None)
        versioned_fields = self._get_versioned_fields()
        vals_contain_versioned_fields = set(vals).intersection(versioned_fields)

        if vals_contain_versioned_fields:
            for record in self:
                rec = record._with_history_context()
                rec_db_contents[rec.id] = {f: rec[f] for f in versioned_fields}
                rec_db_translations[rec.id] = {
                    f: stored.copy()
                    for f in versioned_fields
                    if callable(rec._fields[f].translate) and (stored := rec._get_stored_translations(f))
                }

        # Call super().write before generating the patch to be sure we perform
        # the diff on sanitized data
        write_result = super().write(vals)
        if not vals_contain_versioned_fields:
            return write_result

        for record in self:
            rec = record._with_history_context()
            fields_data = rec._fields
            if any(f in vals and fields_data[f].type == 'html' and not fields_data[f].sanitize for f in versioned_fields):
                raise ValidationError(  # pylint: disable=missing-gettext
                    f"Ensure all versioned fields ( {versioned_fields} ) in model {rec._name} are declared as sanitize=True"
                )

            new_revisions = {}
            for field in versioned_fields:
                new_content = rec[field] or ""
                old_content = rec_db_contents[rec.id][field] or ""
                is_html = fields_data[field].type == 'html'
                # A text that was empty is being initialized (e.g. arch_db when creating a view).
                if new_content != old_content and (old_content or is_html):
                    field_revs = list(rec._get_valid_revisions(field, old_content))
                    patcher = generate_patch if is_html else generate_text_patch
                    revision = {
                        "patch": patcher(new_content, old_content),
                        "revision_id": field_revs[0]["revision_id"] + 1 if field_revs else 1,
                        "create_date": self.env.cr.now().isoformat(),
                        "create_uid": self.env.uid,
                        "create_user_name": self.env.user.name,
                    }
                    if not is_html:
                        revision["checksum"] = self._get_content_checksum(new_content)
                    if stored := rec_db_translations[rec.id].get(field):
                        # Translations of the terms that are kept can still be found on the record.
                        new_terms = set(ParsedTranslation(fields_data[field], new_content).terms)
                        translations = stored.extract_term_translations(rec.env, fields_data[field], rec.env.lang or 'en_US')
                        if lost_translations := {
                            lang: lost_terms
                            for lang, terms in translations.items()
                            if (lost_terms := {term: value for term, value in terms.items() if term not in new_terms})
                        }:
                            revision["translations"] = lost_translations
                    field_revs.insert(0, revision)
                    new_revisions[field] = field_revs[:self._revision_history_size_limit]
            if new_revisions:
                history_revs = {
                    **{field: [] for field in versioned_fields},
                    **(rec.revision_history or {}),
                    **new_revisions,
                }
                write_result = super(RevisionMixin, rec).write({"revision_history": history_revs}) and write_result

        return write_result

    def revision_history_get_content_at_revision(self, field_name, revision_id):
        """Get the requested field content restored at ``revision_id``."""
        self.ensure_one()
        rec = self._with_history_context()
        patcher = apply_patch if rec._fields[field_name].type == 'html' else apply_text_patch
        content = rec[field_name] or ""
        for revision in rec._get_valid_revisions(field_name, content):
            if revision["revision_id"] >= revision_id:
                content = patcher(content, revision["patch"])
        return content

    def revision_history_get_comparison_at_revision(self, field_name, revision_id):
        """Return an HTML comparison between ``revision_id`` and the current value of an HTML field."""
        self.ensure_one()
        return generate_comparison(self.revision_history_get_content_at_revision(field_name, revision_id), self[field_name] or "")

    def revision_history_get_unified_diff_at_revision(self, field_name, revision_id):
        """Return a unified diff between ``revision_id`` and the current value of an HTML field."""
        self.ensure_one()
        return generate_unified_diff(self[field_name] or "", self.revision_history_get_content_at_revision(field_name, revision_id))
