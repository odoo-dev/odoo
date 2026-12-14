# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg2.errors import CheckViolation

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestNightShift(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tz = ZoneInfo('Europe/Brussels')
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Nights',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': 20, 'hour_to': 4})
                for day in range(5)
            ],
        })
        cls.monday = date(2026, 6, 8)

    def _local(self, day, hour):
        return datetime.combine(day, datetime.min.time(), self.tz) + timedelta(hours=hour)

    def _intervals(self, start, stop):
        intervals = self.calendar._attendance_intervals_batch(start, stop)[False]
        return [(interval_start, interval_stop) for interval_start, interval_stop, _attendance in intervals]

    def test_night_shift_line(self):
        night = self.calendar.attendance_ids[0]
        self.assertTrue(night._is_night_shift())
        self.assertRecordValues(night, [{'duration_hours': 8.0, 'duration_based': False, 'day_period': 'full_day'}])
        self.assertRecordValues(self.calendar, [{'hours_per_week': 40.0, 'days_per_week': 5.0, 'hours_per_day': 8.0}])

    def test_night_shift_is_one_interval_on_its_start_day(self):
        tuesday = self.monday + timedelta(days=1)
        self.assertEqual(self._intervals(self._local(self.monday, 12), self._local(tuesday, 12)), [
            (self._local(self.monday, 20), self._local(tuesday, 4)),
        ])

    def test_night_shift_tail_of_the_previous_day(self):
        tuesday = self.monday + timedelta(days=1)
        self.assertEqual(self._intervals(self._local(tuesday, 0), self._local(tuesday, 24)), [
            (self._local(tuesday, 0), self._local(tuesday, 4)),
            (self._local(tuesday, 20), self._local(tuesday, 24)),
        ])

    def test_week_hours(self):
        self.assertEqual(
            self.calendar.get_work_duration_data(self._local(self.monday, 0), self._local(self.monday, 24 * 7)),
            {'days': 5.0, 'hours': 40.0},
        )

    def test_night_shift_overlap_on_its_day(self):
        self.calendar.attendance_ids = [Command.create({'dayofweek': '0', 'hour_from': 8, 'hour_to': 12})]
        with self.assertRaises(UserError):
            self.calendar.attendance_ids = [Command.create({'dayofweek': '0', 'hour_from': 22, 'hour_to': 23})]

    def test_same_start_and_end_is_not_a_night_shift(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(CheckViolation):
            self.calendar.attendance_ids = [Command.create({'dayofweek': '6', 'hour_from': 8, 'hour_to': 8})]

    def test_duration_spans_to_the_next_day(self):
        line = Form(
            self.env['resource.calendar.attendance'].with_context(default_calendar_id=self.calendar.id),
            view='resource.view_resource_calendar_multi_create_form',
        )
        line.hour_from = 22
        line.hour_to = 23
        line.duration_hours = 8
        self.assertEqual((line.hour_from, line.hour_to), (22.0, 6.0))
