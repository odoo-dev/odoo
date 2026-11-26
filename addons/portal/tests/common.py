# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
import json

from lxml import html

from odoo.tests import HttpCase


class PortalAttachmentListCase(HttpCase):
    """Helpers for pages listing attachments with `portal.attachment_list`."""

    def _create_portal_test_png(self, record, name='image.png'):
        """Attach a 1x1 transparent PNG to `record` and return it."""
        return self.env['ir.attachment'].create({
            'name': name,
            'raw': base64.b64decode(
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
            ),
            'res_model': record._name,
            'res_id': record.id,
        })

    def assertPortalAttachmentList(self, url, attachments):
        """Assert that the page at `url` previews exactly `attachments`.

        Attachments are compared in page order, across all lists. Their scoped
        tokens must open the files for the current visitor, on the route used
        by the component, and no access token may be written on them.
        """
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        components = html.fromstring(response.content).xpath('//owl-component[@name="portal.attachment_list"]')
        self.assertTrue(components)
        values_list = [
            values
            for component in components
            for values in json.loads(component.get('props'))['attachments']
        ]
        self.assertEqual(
            [(values['id'], values['mimetype']) for values in values_list],
            [(attachment.id, attachment.mimetype) for attachment in attachments],
        )
        for attachment, values in zip(attachments, values_list):
            self.assertFalse(attachment.access_token)
            route = 'image' if attachment.mimetype.startswith('image/') else 'content'
            file_response = self.url_open(f"/web/{route}/{attachment.id}?access_token={values['raw_access_token']}")
            self.assertEqual(file_response.status_code, 200)
            self.assertEqual(file_response.headers['Content-Type'], attachment.mimetype)
