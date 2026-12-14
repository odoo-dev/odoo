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

    def test_night_shift_is_cut_at_midnight_on_its_start_day(self):
        tuesday = self.monday + timedelta(days=1)
        intervals = self._intervals(self._local(self.monday, 12), self._local(tuesday, 12))
        self.assertEqual(intervals, [
            (self._local(self.monday, 20), self._local(tuesday, 0)),
            (self._local(tuesday, 0), self._local(tuesday, 4)),
        ])
        self.assertEqual({self.calendar._get_shift_day(start) for start, _stop in intervals}, {self.monday})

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
        self.assertEqual(
            self.calendar.get_work_duration_data(self._local(self.monday, 23), self._local(self.monday, 25)),
            {'days': 0.5, 'hours': 2.0},
        )

    def test_night_shift_counts_its_scheduled_hours_across_dst(self):
        calendar = self.env['resource.calendar'].create({
            'name': 'Saturday nights',
            'attendance_ids': [Command.create({'dayofweek': '5', 'hour_from': 20, 'hour_to': 4})],
        })
        resource = self.env['resource.resource'].create({
            'name': 'Brussels night worker', 'calendar_id': calendar.id, 'tz': 'Europe/Brussels',
        })
        for start_day in (date(2026, 3, 28), date(2026, 10, 24)):
            with self.subTest(start_day=start_day):
                start = self._local(start_day, 20)
                stop = self._local(start_day + timedelta(days=1), 4)
                self.assertEqual(calendar.get_work_duration_data(start, stop)['hours'], 8)
                self.assertEqual(calendar.get_work_hours_count(start, stop), 8)
                self.assertEqual(calendar.plan_hours(8, start, resource=resource), stop)
                self.assertEqual(calendar.plan_hours(-8, stop, resource=resource), start)

    def test_public_holiday_covers_the_night_starting_on_it(self):
        tuesday, wednesday = self.monday + timedelta(days=1), self.monday + timedelta(days=2)
        self.env['resource.calendar.leaves'].create({
            'name': 'Holiday',
            'date_from': self._local(tuesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
            'date_to': self._local(tuesday, 24).astimezone(ZoneInfo('UTC')).replace(tzinfo=None) - timedelta(seconds=1),
        })
        intervals = self.calendar._work_intervals_batch(self._local(self.monday, 0), self._local(wednesday, 24))[False]
        self.assertEqual([(start, stop) for start, stop, _attendance in intervals], [
            (self._local(self.monday, 20), self._local(tuesday, 0)),
            (self._local(tuesday, 0), self._local(tuesday, 4)),
            (self._local(wednesday, 20), self._local(wednesday, 24)),
        ])

    def test_company_holiday_covers_employee_night_in_another_timezone(self):
        self.env.company.tz = 'UTC'
        tuesday = self.monday + timedelta(days=1)
        wednesday = tuesday + timedelta(days=1)
        self.env['resource.calendar.leaves'].create({
            'name': 'Company holiday',
            'calendar_id': self.calendar.id,
            'date_from': datetime.combine(tuesday, datetime.min.time()),
            'date_to': datetime.combine(tuesday, datetime.max.time()),
        })
        intervals = self.calendar._work_intervals_batch(
            self._local(tuesday, 20), self._local(wednesday, 4),
        )[False]
        self.assertFalse(intervals)

    def test_public_holiday_with_exclusive_midnight_end_covers_night(self):
        tuesday = self.monday + timedelta(days=1)
        wednesday = tuesday + timedelta(days=1)
        self.env.company.tz = 'Europe/Brussels'
        self.env['resource.calendar.leaves'].create({
            'name': 'Full Tuesday',
            'calendar_id': self.calendar.id,
            'date_from': self._local(tuesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
            'date_to': self._local(wednesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
        })
        self.assertFalse(self.calendar._work_intervals_batch(
            self._local(tuesday, 20), self._local(wednesday, 4),
        )[False])

    def test_company_holiday_uses_absolute_dates_across_distant_timezones(self):
        company_tz = ZoneInfo('Australia/Sydney')
        employee_tz = ZoneInfo('America/Los_Angeles')
        tuesday = self.monday + timedelta(days=1)
        wednesday = tuesday + timedelta(days=1)
        thursday = wednesday + timedelta(days=1)
        self.env.company.tz = 'Australia/Sydney'
        self.env['resource.calendar.leaves'].create({
            'name': 'Sydney Wednesday holiday',
            'calendar_id': self.calendar.id,
            'date_from': datetime.combine(wednesday, datetime.min.time(), company_tz)
                .astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
            'date_to': datetime.combine(wednesday, datetime.max.time(), company_tz)
                .astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
        })

        def local(day, hour):
            return datetime.combine(day, datetime.min.time(), employee_tz) + timedelta(hours=hour)
        self.assertFalse(self.calendar._work_intervals_batch(local(tuesday, 20), local(wednesday, 4))[False])
        self.assertEqual(
            [(start, stop) for start, stop, _attendance in
             self.calendar._work_intervals_batch(local(wednesday, 20), local(thursday, 4))[False]],
            [(local(wednesday, 20), local(thursday, 0)), (local(thursday, 0), local(thursday, 4))],
        )

    def test_public_holiday_covers_the_night_after_midnight(self):
        tuesday = self.monday + timedelta(days=1)
        self.env['resource.calendar.leaves'].create({
            'name': 'Holiday',
            'date_from': self._local(self.monday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
            'date_to': self._local(tuesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None) - timedelta(seconds=1),
        })
        self.assertFalse(self.calendar._work_intervals_batch(self._local(tuesday, 1), self._local(tuesday, 3))[False])

    def test_working_days_count_a_night_once(self):
        self.env.company.tz = 'Europe/Brussels'
        tuesday, wednesday = self.monday + timedelta(days=1), self.monday + timedelta(days=2)
        self.assertEqual(self.calendar.plan_days(2, self._local(self.monday, 12)), self._local(wednesday, 0))
        self.assertEqual(self.calendar.plan_days(-2, self._local(wednesday, 12)), self._local(tuesday, 0))
        self.assertEqual(self.calendar.plan_days(1, self._local(tuesday, 1)), self._local(tuesday, 4))

    def test_end_of_a_shift_day_is_the_next_day(self):
        self.calendar.attendance_ids[0].hour_to = 4.33
        tuesday = self.monday + timedelta(days=1)
        end = self.calendar._get_shift_day_bounds(self.monday, self.monday, self.tz)[1]
        self.assertEqual(end, self._local(tuesday, 4.33))
        self.assertEqual(self.calendar._get_shift_day(end - timedelta(microseconds=1)), self.monday)
        self.assertEqual(self.calendar._get_shift_day(end), tuesday)

    def test_night_shift_overlap_on_its_day(self):
        self.calendar.attendance_ids = [Command.create({'dayofweek': '0', 'hour_from': 8, 'hour_to': 12})]
        with self.assertRaises(UserError):
            self.calendar.attendance_ids = [Command.create({'dayofweek': '0', 'hour_from': 22, 'hour_to': 23})]

    def test_night_shift_tail_overlaps_the_next_day(self):
        with self.assertRaises(UserError):
            self.calendar.attendance_ids = [Command.create({'dayofweek': '1', 'hour_from': 2, 'hour_to': 6})]
        self.calendar.attendance_ids = [Command.create({'dayofweek': '1', 'hour_from': 4, 'hour_to': 6})]

    def test_variable_night_shift_tail_overlaps_the_next_day(self):
        calendar = self.env['resource.calendar'].create({
            'name': 'Variable nights',
            'calendar_type': 'variable',
            'attendance_ids': [Command.create({
                'date': self.monday, 'hour_from': 20, 'hour_to': 4, 'recurrency': True, 'recurrency_type': 'weeks',
            })],
        })
        with self.assertRaises(UserError):
            calendar.attendance_ids = [Command.create({
                'date': self.monday + timedelta(weeks=2, days=1), 'hour_from': 2, 'hour_to': 6,
            })]

    def test_ended_night_recurrence_has_no_tail(self):
        calendar = self.env['resource.calendar'].create({
            'name': 'Variable nights',
            'calendar_type': 'variable',
            'attendance_ids': [Command.create({
                'date': self.monday - timedelta(weeks=1), 'hour_from': 20, 'hour_to': 4, 'recurrency': True,
                'recurrency_type': 'weeks', 'recurrency_end_type': 'date', 'recurrency_until': self.monday,
            })],
        })
        calendar.attendance_ids = [
            Command.create({'date': self.monday + timedelta(days=1), 'hour_from': 4, 'hour_to': 6}),
            Command.create({'date': self.monday + timedelta(days=8), 'hour_from': 2, 'hour_to': 6}),
        ]

    def test_week_shows_the_night_starting_the_day_before(self):
        tuesday = self.monday + timedelta(days=1)
        attendances = self.calendar.get_attendances(tuesday, tuesday, ['hour_from'])
        self.assertEqual(sorted(attendance['date'] for attendance in attendances), [self.monday, tuesday])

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

    def test_duration_of_a_whole_day(self):
        line = Form(
            self.env['resource.calendar.attendance'].with_context(default_calendar_id=self.calendar.id),
            view='resource.view_resource_calendar_multi_create_form',
        )
        line.hour_from = 8
        line.hour_to = 9
        line.duration_hours = 24
        self.assertEqual((line.hour_from, line.hour_to), (0.0, 24.0))

    def test_night_tail_overlaps_duration_based_attendance(self):
        for calendar_type in ('fixed', 'variable'):
            with self.subTest(calendar_type=calendar_type):
                monday = {'dayofweek': '0'} if calendar_type == 'fixed' else {'date': self.monday}
                tuesday = {'dayofweek': '1'} if calendar_type == 'fixed' else {'date': self.monday + timedelta(days=1)}
                calendar = self.env['resource.calendar'].create({
                    'name': 'Night then duration',
                    'calendar_type': calendar_type,
                    'attendance_ids': [Command.create({**monday, 'hour_from': 20, 'hour_to': 10})],
                })
                with self.assertRaises(UserError):
                    calendar.attendance_ids = [Command.create({**tuesday, 'duration_hours': 8})]
                calendar.attendance_ids.hour_to = 4
                calendar.attendance_ids = [Command.create({**tuesday, 'duration_hours': 8})]
                self.assertEqual(
                    calendar.get_work_duration_data(self._local(self.monday, 0), self._local(self.monday, 48))['hours'],
                    16,
                )

    def test_resource_specific_leave_keeps_explicit_midnight_bounds(self):
        tuesday = self.monday + timedelta(days=1)
        wednesday = tuesday + timedelta(days=1)
        resource = self.env['resource.resource'].create({
            'name': 'Night resource', 'calendar_id': self.calendar.id, 'tz': 'Europe/Brussels',
        })
        self.env['resource.calendar.leaves'].create({
            'name': 'Exact time off',
            'resource_id': resource.id,
            'date_from': self._local(tuesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
            'date_to': self._local(wednesday, 0).astimezone(ZoneInfo('UTC')).replace(tzinfo=None),
        })
        intervals = self.calendar._work_intervals_batch(
            self._local(self.monday, 20), self._local(wednesday, 4),
            resources_per_tz={self.tz: resource},
        )[resource.id]
        self.assertEqual([(start, stop) for start, stop, _attendance in intervals], [
            (self._local(self.monday, 20), self._local(tuesday, 0)),
            (self._local(wednesday, 0), self._local(wednesday, 4)),
        ])
