# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime

from odoo import SUPERUSER_ID, Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestNightShiftTimesheet(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = 'UTC'
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Monday night',
            'company_id': cls.env.company.id,
            'attendance_ids': [Command.create({'dayofweek': '0', 'hour_from': 20, 'hour_to': 4})],
        })

    def _holiday_hours(self, start, stop):
        leave = self.env['resource.calendar.leaves'].create({
            'name': 'Night holiday',
            'calendar_id': self.calendar.id,
            'date_from': start,
            'date_to': stop,
        })
        return leave._work_time_per_day(self.calendar)[self.calendar.id][leave.id][False]

    def test_whole_day_holiday_counts_the_full_night_on_its_start_day(self):
        self.assertEqual(
            self._holiday_hours(datetime(2026, 6, 8), datetime(2026, 6, 8, 23, 59, 59)),
            [(date(2026, 6, 8), 8.0)],
        )

    def test_partial_holiday_groups_both_night_pieces_on_one_shift_day(self):
        self.assertEqual(
            self._holiday_hours(datetime(2026, 6, 8, 22), datetime(2026, 6, 9, 2)),
            [(date(2026, 6, 8), 4.0)],
        )

    def test_next_day_holiday_does_not_take_the_previous_night_tail(self):
        self.assertEqual(
            self._holiday_hours(datetime(2026, 6, 9), datetime(2026, 6, 9, 23, 59, 59)),
            [],
        )

    def test_whole_day_holiday_creates_one_full_shift_timesheet(self):
        employee = self.env['hr.employee'].create({
            'name': 'Night worker',
            'company_id': self.env.company.id,
            'resource_calendar_id': self.calendar.id,
        })
        leave = self.env['resource.calendar.leaves'].create({
            'name': 'Monday holiday',
            'company_id': self.env.company.id,
            'calendar_id': self.calendar.id,
            'date_from': datetime(2026, 6, 8),
            'date_to': datetime(2026, 6, 8, 23, 59, 59),
        })
        lines = leave.timesheet_ids.filtered(lambda line: line.employee_id == employee)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.date, date(2026, 6, 8))
        self.assertEqual(lines.unit_amount, 8.0)

    def test_full_day_leave_logs_its_own_night(self):
        calendar = self.env['resource.calendar'].create({
            'name': 'Sunday and Monday nights',
            'company_id': self.env.company.id,
            'attendance_ids': [
                Command.create({'dayofweek': day, 'hour_from': 20, 'hour_to': 4}) for day in ('6', '0')
            ],
        })
        employee = self.env['hr.employee'].create({
            'name': 'Night worker on leave',
            'company_id': self.env.company.id,
            'tz': 'UTC',
            'resource_calendar_id': calendar.id,
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
        })
        leave = self.env['hr.leave'].create({
            'employee_id': employee.id,
            'work_entry_type_id': self.env['hr.work.entry.type'].create({
                'name': 'Night off',
                'code': 'NIGHTOFFTS',
                'requires_allocation': False,
                'request_unit': 'day',
                'unit_of_measure': 'day',
                'count_as': 'absence',
            }).id,
            'request_date_from': date(2026, 6, 8),
            'request_date_to': date(2026, 6, 8),
        })
        leave.with_user(SUPERUSER_ID).action_approve()
        self.assertEqual(
            [(line.date, round(line.unit_amount, 2)) for line in leave.timesheet_ids],
            [(date(2026, 6, 8), 8.0)],
        )
