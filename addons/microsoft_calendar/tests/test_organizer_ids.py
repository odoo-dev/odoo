from datetime import timedelta
from unittest.mock import ANY, patch

from freezegun import freeze_time

from odoo import SUPERUSER_ID, fields
from odoo.exceptions import UserError
from odoo.tests import new_test_user

from odoo.addons.microsoft_calendar.models.res_users import User
from odoo.addons.microsoft_calendar.tests.common import TestCommon, mock_get_token
from odoo.addons.microsoft_calendar.utils.microsoft_calendar import MicrosoftCalendarService
from odoo.addons.microsoft_calendar.utils.microsoft_event import MicrosoftEvent


@patch.object(User, '_get_microsoft_calendar_token', mock_get_token)
@patch.object(MicrosoftCalendarService, 'get_events')
@patch.object(MicrosoftCalendarService, 'delete')
@patch.object(MicrosoftCalendarService, 'patch')
class TestOrganizerIds(TestCommon):

    def _mailbox_events(self, events, mailbox, is_organizer, modified='2021-01-01T00:00:00Z'):
        """ The same Outlook meeting seen from one mailbox: ids of that mailbox, shared iCalUIds. """
        return [
            dict(
                event,
                id=f"{mailbox}_{event['id']}",
                iCalUId=f"NEW_{event['iCalUId']}",
                seriesMasterId=event['seriesMasterId'] and f"{mailbox}_{event['seriesMasterId']}",
                isOrganizer=is_organizer,
                lastModifiedDateTime=modified,
            )
            for event in events
        ]

    def _run_post_commit_hooks(self):
        # call_post_commit_hooks leaves the hooks in the queue, which would run them again at the next call
        self.call_post_commit_hooks()
        self.env.cr.postcommit.clear()

    def _sync(self, user, events, mock_get_events):
        mock_get_events.return_value = (MicrosoftEvent(events), 'NEXT_SYNC_TOKEN')
        user.with_user(user).sudo()._sync_microsoft_calendar()
        self._run_post_commit_hooks()

    def test_organizer_sync_replaces_attendee_ids_of_series(self, mock_patch, mock_delete, mock_get_events):
        """
        An attendee syncs an Outlook series before its organizer: the organizer's sync replaces the
        attendee's ids, so a change made in Odoo then reaches the organizer's series.
        """
        outlook_events = self.recurrent_event_from_outlook_organizer
        self._sync(self.attendee_user, self._mailbox_events(outlook_events, 'B', False), mock_get_events)
        recurrence = self.env['calendar.recurrence'].search([('ms_universal_event_id', '=', 'NEW_REC456')])
        self.assertEqual(recurrence.microsoft_id, 'B_REC123')

        organizer_events = self._mailbox_events(outlook_events, 'A', True)
        self._sync(self.organizer_user, organizer_events, mock_get_events)
        self.assertEqual(recurrence.microsoft_id, 'A_REC123')
        expected_ids = {(event['iCalUId'], event['id'], 'A_REC123') for event in organizer_events[1:]}
        self.assertEqual(
            {(event.ms_universal_event_id, event.microsoft_id, event.microsoft_recurrence_master_id) for event in recurrence.calendar_event_ids},
            expected_ids,
        )

        # the attendee's next sync must not put their ids back
        self._sync(self.attendee_user, self._mailbox_events(outlook_events, 'B', False), mock_get_events)
        self.assertEqual(recurrence.microsoft_id, 'A_REC123')
        self.assertEqual(set(recurrence.calendar_event_ids.mapped('microsoft_id')), {event['id'] for event in organizer_events[1:]})

        occurrence = recurrence.calendar_event_ids.sorted('start')[1]
        mock_delete.reset_mock()
        occurrence.with_user(self.organizer_user).write({'active': False})
        self._run_post_commit_hooks()
        mock_delete.assert_called_once_with(occurrence.microsoft_id, token=mock_get_token(self.organizer_user), timeout=ANY)
        self.assertTrue(occurrence.microsoft_id.startswith('A_'))

    @freeze_time('2021-09-20')
    def test_organizer_sync_replaces_attendee_ids_of_single_event(self, mock_patch, mock_delete, mock_get_events):
        """
        An attendee syncs a single Outlook event before its organizer: the organizer's sync replaces the
        attendee's id, even when the Outlook event is older than the Odoo record and is not applied.
        """
        outlook_event = dict(
            self.simple_event_from_outlook_organizer,
            isOrganizer=True,
            attendees=self.recurrent_event_from_outlook_attendee[0]['attendees'],
        )
        # the organizer already synced before the meeting was created
        self._sync(self.organizer_user, [], mock_get_events)
        self._sync(self.attendee_user, self._mailbox_events([outlook_event], 'B', False), mock_get_events)
        event = self.env['calendar.event'].search([('ms_universal_event_id', '=', 'NEW_456')])
        self.assertEqual(event.microsoft_id, 'B_123')

        # the organizer's change is refused by Outlook (404 on the attendee's id), logged, and stays to sync
        mock_patch.return_value = False
        with self.assertLogs('odoo.addons.microsoft_calendar.models.microsoft_sync', 'WARNING') as logs:
            event.with_user(self.organizer_user).write({'location': 'Room 1'})
            self._run_post_commit_hooks()
        refused = [line for line in logs.output if 'did not update' in line]
        self.assertEqual(len(refused), 1, logs.output)
        self.assertIn('B_123', refused[0])
        self.assertTrue(event.need_sync_m)

        mock_patch.reset_mock(return_value=True)
        mock_patch.return_value = True
        self._sync(self.organizer_user, self._mailbox_events([outlook_event], 'A', True), mock_get_events)
        self.assertEqual(event.microsoft_id, 'A_123')
        mock_patch.assert_called_once_with('A_123', ANY, token=mock_get_token(self.organizer_user), timeout=ANY)
        self.assertEqual(mock_patch.call_args.args[1]['location'], {'displayName': 'Room 1'})
        event.invalidate_recordset(['need_sync_m'])
        self.assertFalse(event.need_sync_m)

        self._sync(self.attendee_user, self._mailbox_events([outlook_event], 'B', False), mock_get_events)
        self.assertEqual(event.microsoft_id, 'A_123')


    def test_attendee_sync_updates_series_holding_organizer_ids(self, mock_patch, mock_delete, mock_get_events):
        """
        Once the series holds the organizer's ids, the attendee's sync must still apply a change of the
        series made in Outlook, although it reads the series under the attendee's own ids.
        """
        outlook_events = self.recurrent_event_from_outlook_organizer
        self._sync(self.attendee_user, self._mailbox_events(outlook_events, 'B', False), mock_get_events)
        self._sync(self.organizer_user, self._mailbox_events(outlook_events, 'A', True), mock_get_events)
        recurrence = self.env['calendar.recurrence'].search([('ms_universal_event_id', '=', 'NEW_REC456')])
        self.assertEqual(recurrence.microsoft_id, 'A_REC123')
        occurrence_count = len(recurrence.calendar_event_ids)

        # the organizer moves the series one hour later in Outlook, the attendee's sync reads it first
        moved_events = []
        for outlook_event in outlook_events:
            moved_events.append(dict(outlook_event, subject='moved series', **{
                key: dict(outlook_event[key], dateTime=(
                    fields.Datetime.to_datetime(outlook_event[key]['dateTime'][:19].replace('T', ' ')) + timedelta(hours=1)
                ).strftime('%Y-%m-%dT%H:%M:%S.0000000'))
                for key in ('start', 'end')
            }))
        self._sync(self.attendee_user, self._mailbox_events(moved_events, 'B', False, modified='2100-01-01T00:00:00Z'), mock_get_events)

        self.env.invalidate_all()
        events = recurrence.calendar_event_ids.sorted('start')
        self.assertEqual(len(events), occurrence_count)
        self.assertEqual(set(events.mapped('name')), {'moved series'})
        self.assertEqual(
            [str(event.start) for event in events],
            sorted(outlook_event['start']['dateTime'][:19].replace('T', ' ') for outlook_event in moved_events[1:]),
        )

    @patch.object(MicrosoftCalendarService, 'insert', return_value=('B_1', 'UID_B1'))
    def test_event_inserted_without_organizer_belongs_to_sender(self, mock_insert, mock_patch, mock_delete, mock_get_events):
        """
        An event without organizer is created in Outlook by the user who syncs it, who organizes it there:
        it becomes their event in Odoo too, and they keep editing it.
        """
        event = self.env['calendar.event'].with_user(self.attendee_user).create({
            'name': 'no organizer',
            'start': self.start_date,
            'stop': self.end_date,
            'user_id': False,
            'partner_ids': [(4, self.attendee_user.partner_id.id)],
        })
        self._run_post_commit_hooks()
        event.invalidate_recordset()
        mock_insert.assert_called_once()
        self.assertEqual((event.user_id, event.microsoft_id), (self.attendee_user, 'B_1'))
        self.assertTrue(event.with_user(self.attendee_user).user_can_edit)
        event.with_user(self.attendee_user).write({'location': 'Room 1'})
        self._run_post_commit_hooks()
        mock_patch.assert_called_once_with('B_1', ANY, token=mock_get_token(self.attendee_user), timeout=ANY)


class TestOrganizerUnsynced(TestCommon):

    def setUp(self):
        super().setUp()
        self.create_events_for_tests()
        self.other_user = new_test_user(self.env, login='other_user', groups='base.group_user')
        self.simple_event.partner_ids |= self.other_user.partner_id
        self.simple_event.with_context(dont_notify=True).write({'microsoft_id': 'A_123', 'need_sync_m': False})

    def test_event_read_only_when_organizer_cannot_sync(self):
        """
        Only the organizer's account can update the Outlook event: when it cannot be used while an attendee
        syncs, nobody can edit the event in Odoo, the organizer included, and the error names the organizer.
        """
        def organizer_stopped():
            self.organizer_user.microsoft_synchronization_stopped = True

        def organizer_not_connected():
            self.organizer_user.microsoft_calendar_rtoken = False

        def organizer_not_odoo_user():
            self.simple_event.with_context(dont_notify=True).user_id = False

        for case, organizer_name in (
            (organizer_stopped, self.organizer_user.name),
            (organizer_not_connected, self.organizer_user.name),
            (organizer_not_odoo_user, 'not an Odoo user'),
        ):
            with self.subTest(case=case.__name__), self.env.cr.savepoint() as savepoint:
                case()
                for user in (self.organizer_user, self.attendee_user, self.other_user):
                    event = self.simple_event.with_user(user)
                    self.assertFalse(event.user_can_edit, user.login)
                    with self.assertRaisesRegex(UserError, organizer_name):
                        event.write({'location': 'Room 1'})
                # the changes of the case are in the cache only: write them so the rollback undoes them
                self.env.flush_all()
                savepoint.rollback()
                self.env.invalidate_all(flush=False)

    def test_event_editable_when_organizer_syncs_nobody_does_or_global_pause(self):
        """ The event stays editable when the organizer syncs, when no attendee would undo the change,
        or during a global pause, as if there were no synchronization. """
        def organizer_syncs():
            pass

        def nobody_syncs():
            (self.organizer_user | self.attendee_user).microsoft_synchronization_stopped = True

        def global_pause():
            self.organizer_user.microsoft_synchronization_stopped = True
            self.env['ir.config_parameter'].sudo().set_param('microsoft_calendar_sync_paused', True)

        for case in (organizer_syncs, nobody_syncs, global_pause):
            with self.subTest(case=case.__name__), self.env.cr.savepoint() as savepoint:
                case()
                for user in (self.organizer_user, self.attendee_user, self.other_user):
                    event = self.simple_event.with_user(user)
                    self.assertTrue(event.user_can_edit, user.login)
                    event.write({'location': f'Room {user.login}'})
                    self.assertEqual(self.simple_event.location, f'Room {user.login}')
                # the changes of the case are in the cache only: write them so the rollback undoes them
                self.env.flush_all()
                savepoint.rollback()
                self.env.invalidate_all(flush=False)

    def test_system_changes_are_not_refused(self):
        """
        A cron, a server action or the cancellation of an appointment changes the event as the system:
        refusing it would block the whole process, so it goes through even when users cannot edit.
        """
        self.organizer_user.microsoft_synchronization_stopped = True
        self.assertFalse(self.simple_event.with_user(self.attendee_user).user_can_edit)
        self.simple_event.with_user(SUPERUSER_ID).write({'location': 'Room 1'})
        self.assertEqual(self.simple_event.location, 'Room 1')
        self.simple_event.with_user(self.organizer_user).sudo().action_archive()
        self.assertFalse(self.simple_event.active)
