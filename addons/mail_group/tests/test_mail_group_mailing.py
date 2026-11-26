from ast import literal_eval

from odoo.addons.mail_group.tests.common import TestMailListCommon
from odoo.addons.portal.tests.common import PortalAttachmentListCase
from odoo.tests.common import tagged, users


@tagged("mail_group", "mail_mail", "post_install", "-at_install")
class TestMailGroupMailing(TestMailListCommon, PortalAttachmentListCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_group.moderation = False

    @users("employee")
    def test_mail_mail_headers(self):
        """ Test headers notably unsubscribe headers """
        test_group = self.test_group.with_env(self.env)
        # don't contact yourself, banned people receive outgoing emails
        expected_recipients = self.test_group_member_1 + self.test_group_member_2 + self.test_group_member_3_banned

        with self.mock_mail_gateway(mail_unlink_sent=False):
            test_group.message_post(
                body="<p>Test Body</p>",
            )

        self.assertEqual(len(self._new_mails), len(expected_recipients))

        for member in expected_recipients:
            mail = self._find_mail_mail_wemail(member.email, "outgoing")
            unsubscribe_url = literal_eval(mail.headers).get("List-Unsubscribe").strip('<>')
            _response = self.url_open(unsubscribe_url, method='POST')

        self.assertEqual(test_group.member_ids, self.test_group_member_4_emp,
                         "Mail Group: people should have been unsubscribed")

    def test_portal_message_attachment_list(self):
        """Check the attachment previews of group messages on the portal.

        This includes nested replies and the "Reference" section.
        """
        message = self.test_group_msg_2_accepted
        attachment = self._create_portal_test_png(self.test_group)
        message.attachment_ids = attachment
        reply = self.env['mail.group.message'].create({
            'subject': 'Re: Test message accepted',
            'mail_group_id': self.test_group.id,
            'group_message_parent_id': message.id,
            'moderation_status': 'accepted',
            'email_from': '"Bob" <bob@test.com>',
        })
        reply_attachment = self._create_portal_test_png(self.test_group, 'reply.png')
        reply.attachment_ids = reply_attachment

        slug = self.env['ir.http']._slug
        group_url = f'/groups/{slug(self.test_group)}'
        for url, attachments in (
            (group_url, attachment + reply_attachment),  # reply nested in the thread
            (f'{group_url}/{slug(message)}', attachment + reply_attachment),  # follow-ups
            # reference: the parent is shown with its replies
            (f'{group_url}/{slug(reply)}', reply_attachment + attachment + reply_attachment),
        ):
            with self.subTest(url=url):
                self.assertPortalAttachmentList(url, attachments)
