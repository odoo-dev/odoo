from datetime import timedelta
from unittest.mock import ANY, patch

from freezegun import freeze_time

from odoo import fields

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
