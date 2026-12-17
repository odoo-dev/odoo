import json
from unittest.mock import MagicMock, patch

from odoo.tests import HttpCase, tagged

from odoo.addons.bus.tests.common import BusResult
from odoo.addons.bus.tools.notifications import json_dump
from odoo.addons.mail.tests.common import MailCommon
from odoo.addons.mail.tools.discuss import Store


@tagged("mail_thread", "post_install", "-at_install")
class TestMailThreadLive(HttpCase, MailCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_portal_user()
        cls.record, cls.record_admin, cls.record_deleted = cls.env["mail.test.access"].create([
            {"access": "logged", "name": "Kitchen Assembly"},
            {"access": "admin", "name": "Admin only"},
            {"access": "logged", "name": "Deleted"},
        ])
        cls.record_deleted.unlink()

    def _data_changed(self, record, request_list):
        return BusResult(
            (record, "thread"),
            "mail.thread/data_changed",
            {"id": record.id, "model": record._name, "request_list": request_list},
        )

    @patch("odoo.addons.bus.models.ir_websocket.wsrequest", new=MagicMock())
    def test_subscription(self):
        """ Only internal users who can read the messages of a record listen to its chatter. """
        # everyone can read it, but its messages need write access
        record_locked = self.env["mail.test.access.custo"].create({"is_locked": True})
        for user, expected in [
            (self.user_employee, {self.record}),
            (self.user_admin, {self.record, self.record_admin, record_locked}),
            (self.user_portal, set()),
        ]:
            with self.subTest(user=user.name):
                channels = self.env["ir.websocket"].with_user(user)._build_bus_channel_list([
                    f"{record._name}_{record.id}"
                    for record in (self.record, self.record_admin, self.record_deleted, record_locked)
                ])
                self.assertEqual(
                    {c[0] for c in channels if isinstance(c, tuple) and c[1] == "thread"}, expected,
                )

    def test_data_changed(self):
        """ The changes of a record are sent once per transaction to its open chatters. """
        record = self.record.with_user(self.user_employee)
        with self.assertBus([self._data_changed(record, ["attachments", "followers", "messages"])]):
            record.message_subscribe(partner_ids=self.partner_portal.ids)
            message = record.message_post(body="Hello", attachments=[("plan.txt", b"plan")])
            record.message_post(body="Note", subtype_xmlid="mail.mt_note")
        # turning off "Discussions" keeps the follower, but changes the recipients
        with self.assertBus([self._data_changed(record, ["followers"])]):
            record.message_subscribe(
                partner_ids=self.partner_portal.ids,
                subtype_ids=self.env.ref("mail.mt_note").ids,
            )
        # removed from the attachments of the record, but kept on the message
        with self.assertBus([
            BusResult(self.user_employee, "mail.record/insert"),
            self._data_changed(record, ["attachments"]),
        ]):
            message.sudo().attachment_ids._unlink_from_thread_and_notify(message)
        activity_record = self.env["mail.test.activity"].create({"name": "Activities"})
        with self.assertBus([
            BusResult(self.env.user, "mail.activity/updated"),
            # the assignee follows the record
            self._data_changed(activity_record, ["activities", "followers"]),
        ]):
            activity_record.activity_schedule("mail.mail_activity_data_todo")
        # a deleted record has no chatter to update
        with self.assertBus([]):
            record.message_post(body="Bye")
            record.sudo().unlink()

    def test_new_comment(self):
        """ The content of a comment is sent to the open chatters, for one record at a time. """
        for record in [
            self.record.with_user(self.user_employee),
            self.record.with_user(self.user_portal).sudo(),
            self.partner_employee.with_user(self.user_employee),
        ]:
            with self.subTest(record=record, user=record.env.user), self.assertBus(lambda: [
                BusResult(
                    (record, "thread"),
                    "mail.thread/new_message",
                    {
                        "id": record.id,
                        "model": record._name,
                        "store_data": {
                            **expected,
                            "mail.message": [{
                                key: value
                                for key, value in expected["mail.message"][0].items()
                                if key not in ("is_bookmarked", "needaction", "needaction_done")
                            }],
                        },
                    },
                ),
            ]):
                message = record.message_post(
                    body="Hello", message_type="comment", partner_ids=self.partner_portal.ids,
                )
                # what an internal user fetches when they open the chatter
                expected = json.loads(json_dump(
                    Store().add(message.with_user(self.user_admin).sudo(), "_store_message_fields"),
                ))
        records = self.record + self.record_admin
        with self.assertBus([self._data_changed(record, ["messages"]) for record in records]):
            for record in records:
                record.message_post(body="Hello", message_type="comment")
        with self.assertBus([self._data_changed(self.record, ["messages"])]):
            self.record.message_post(body="Bye", message_type="comment").unlink()

    def test_private_notification(self):
        """ The updates of a notification are only for its recipients, not for the open chatters. """
        message = self.record.message_notify(body="Private", partner_ids=self.partner_employee.ids)
        with self.assertBus([BusResult(self.user_employee, "mail.record/insert")]):
            message.with_user(self.user_employee).sudo()._message_reaction(
                "\N{THUMBS UP SIGN}", "add", self.partner_employee, self.env["mail.guest"],
            )

    def test_typing(self):
        """ Typing in a chatter is sent to the open chatters of the record. """
        self.authenticate(self.user_employee.login, self.user_employee.login)
        with self.assertBus([
            BusResult(
                (self.record, "thread"),
                "mail.thread/typing_status",
                {
                    "id": self.record.id,
                    "is_typing": True,
                    "model": self.record._name,
                    "partner_id": self.partner_employee.id,
                    "store_data": {
                        "res.partner": [{"id": self.partner_employee.id, "name": "Ernest Employee"}],
                    },
                },
            ),
        ]):
            for record in self.record + self.record_admin + self.record_deleted:
                self.make_jsonrpc_request("/mail/thread/notify_typing", {
                    "is_typing": True,
                    "thread_id": record.id,
                    "thread_model": record._name,
                })
