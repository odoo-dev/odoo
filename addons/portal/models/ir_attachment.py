# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _portal_get_attachment_list_values(self):
        """Return the values used by `portal.attachment_list` to preview self.

        URLs use scoped access tokens, computed without any write, that grant
        access to the content. No access right is bypassed: to list the
        attachments of a document the visitor cannot read (e.g. reached with
        an access token), check access to that document, then pass a sudo
        recordset.

        :returns: one dict per attachment in self
        :rtype: list[dict]
        """
        return [{
            'id': attachment.id,
            'checksum': attachment.checksum,
            'has_thumbnail': attachment.has_thumbnail,
            'mimetype': attachment.mimetype,
            'name': attachment.name,
            'raw_access_token': attachment._get_raw_access_token(),
            'thumbnail_access_token': attachment.has_thumbnail and attachment._get_thumbnail_token(),
            'type': attachment.type,
            'url': attachment.url,
        } for attachment in self]
