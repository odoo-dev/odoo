from odoo import fields, models
from odoo.tools.translate import html_translate


class PortalEntry(models.Model):
    _name = "portal.entry"
    _description = "Portal Entry"
    _order = "sequence, id"

    name = fields.Char("Title of Card", required=True, translate=True)
    url = fields.Char("Target URL")
    description = fields.Text("Description of Card", translate=True)
    content = fields.Html(
        "Text Content",
        translate=html_translate,
        help="Text displayed between the cards or in the sidebar, for the entries of the text categories",
    )
    image = fields.Binary("Image")
    sequence = fields.Integer("sequence", default="999")
    placeholder_count = fields.Char("Placeholder Count")
    category = fields.Char("Category", default="common_category")
    show_in_portal = fields.Boolean("Show in Portal", default=True)
    is_config_card = fields.Boolean("Config Card", default=False)

    # Override me to add custom logic
    def _filter_visible_portal_cards(self):
        return self.filtered(lambda entry: entry.is_config_card and not entry.placeholder_count)
