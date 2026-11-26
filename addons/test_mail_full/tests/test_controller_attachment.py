# Part of Odoo. See LICENSE file for full copyright and licensing details.

import odoo
from odoo.addons.mail.tests.common_controllers import MailControllerAttachmentCommon
from odoo.exceptions import AccessError
from odoo.tools import mute_logger


@odoo.tests.tagged("-at_install", "post_install", "mail_controller")
class TestPortalAttachmentController(MailControllerAttachmentCommon):

    def test_attachment_upload_portal(self):
        """Test access to upload an attachment on portal"""
        record = self.env["mail.test.portal.no.partner"].create({"name": "Test"})
        token, bad_token, sign, bad_sign, _ = self._get_sign_token_params(record)
        self._execute_subtests_upload(
            record,
            (
                (self.user_public, False),
                (self.user_public, True, token),
                (self.user_public, True, sign),
                (self.guest, False),
                (self.guest, True, token),
                (self.guest, True, sign),
                (self.user_portal, False),
                (self.user_portal, False, bad_token),
                (self.user_portal, False, bad_sign),
                (self.user_portal, True, token),
                (self.user_portal, True, sign),
                (self.user_employee, True),
                (self.user_employee, True, bad_token),
                (self.user_employee, True, bad_sign),
                (self.user_employee, True, token),
                (self.user_employee, True, sign),
                (self.user_admin, True),
                (self.user_admin, True, bad_token),
                (self.user_admin, True, bad_sign),
                (self.user_admin, True, token),
                (self.user_admin, True, sign),
            ),
        )

    def test_portal_attachment_list_values_access(self):
        """Check that `portal.attachment_list` values respect access rights.

        An unreadable attachment raises instead of exposing its tokens. A sudo
        recordset, given after checking access to the document, gets them
        without writing an access token on the attachment.
        """
        record = self.env["mail.test.portal"].create({"name": "Test"})
        attachment = self.env["ir.attachment"].create({
            "name": "test.txt",
            "raw": b"test",
            "res_model": record._name,
            "res_id": record.id,
        })
        with self.assertRaises(AccessError), mute_logger("odoo.addons.base.models.ir_access", "odoo.addons.base.models.ir_attachment"):
            attachment.with_user(self.user_public)._portal_get_attachment_list_values()

        [values] = attachment.with_user(self.user_public).sudo()._portal_get_attachment_list_values()
        self.assertEqual(values["id"], attachment.id)
        self.assertEqual(values["raw_access_token"], attachment._get_raw_access_token())
        self.assertFalse(attachment.access_token)
