# Part of Odoo. See LICENSE file for full copyright and licensing details.

from random import randint

from odoo import fields, models


class HtmlEditorMediaTag(models.Model):
    """Tags used to categorize media (images, documents, ...) in the media library.

    They are set from the attachments only (see `media_tag_ids`), which requires
    the write access on them. A field listing the attachments of a tag would
    bypass it: the ORM only checks the read access on the linked records.
    """

    _name = 'html_editor.media.tag'
    _description = 'Media Tag'
    _order = 'name, id'

    def _default_color(self):
        return randint(1, 11)

    name = fields.Char(required=True, translate=True)
    color = fields.Integer(string='Color Index', default=lambda self: self._default_color())

    # the source term: the same name can be typed in several languages
    _name_uniq = models.UniqueIndex(
        "((name->>'en_US'))",
        'A media tag with the same name already exists.',
    )
