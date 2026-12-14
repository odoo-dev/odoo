# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime

from odoo import Command
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestNightShiftLeave(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        calendar = cls.env['resource.calendar'].create({
            'name': 'Nights',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': 20, 'hour_to': 4})
                for day in range(5)
            ],
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Night Worker',
            'tz': 'UTC',
            'resource_calendar_id': calendar.id,
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
            'wage': 3000,
        })
        cls.work_entry_type = cls.env['hr.work.entry.type'].create({
            'name': 'Night Off',
            'code': 'NIGHTOFF',
            'requires_allocation': False,
            'request_unit': 'half_day',
            'count_as': 'absence',
        })

    def _leave(self, day, duration):
        return self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': self.work_entry_type.id,
            'request_date_from': day,
            'request_date_to': day,
            'request_duration': duration,
        })

    def test_leave_covers_the_night_of_its_day(self):
        full, first_half, second_half = (
            self._leave(date(2026, 6, 9), 'full'),
            self._leave(date(2026, 6, 10), 'am'),
            self._leave(date(2026, 6, 11), 'pm'),
        )
        self.assertRecordValues(full | first_half | second_half, [
            {'date_from': datetime(2026, 6, 9, 20), 'date_to': datetime(2026, 6, 10, 4), 'number_of_days': 1.0},
            {
                'date_from': datetime(2026, 6, 10, 20),
                'date_to': datetime(2026, 6, 10, 23, 59, 59, 999999),
                'number_of_days': 0.5,
            },
            {
                'date_from': datetime(2026, 6, 12),
                'date_to': datetime(2026, 6, 12, 4),
                'number_of_days': 0.5,
            },
        ])
        self.assertEqual(full.number_of_hours, 8.0)

    def test_leave_in_days_counts_a_night_as_one_day(self):
        self.work_entry_type.request_unit = 'day'
        leave = self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': self.work_entry_type.id,
            'request_date_from': date(2026, 6, 8),
            'request_date_to': date(2026, 6, 10),
        })
        self.assertRecordValues(leave, [{'number_of_days': 3.0, 'number_of_hours': 24.0}])

    def test_holiday_inside_a_week_off_keeps_the_time_off_type(self):
        self.env['resource.calendar.leaves'].create({
            'name': 'Holiday',
            'date_from': datetime(2026, 6, 10),
            'date_to': datetime(2026, 6, 10, 23, 59, 59),
        })
        self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': self.work_entry_type.id,
            'request_date_from': date(2026, 6, 8),
            'request_date_to': date(2026, 6, 12),
        })._action_validate()
        entries = self.employee.version_id.generate_work_entries(date(2026, 6, 8), date(2026, 6, 12))
        self.assertEqual(
            sorted((vals['date'], vals['work_entry_type_id'] == self.work_entry_type) for vals in entries),
            [(date(2026, 6, day), day != 10) for day in range(8, 13)],
        )

    def _working_time_type(self):
        return self.env['hr.work.entry.type'].create({
            'name': 'Night Training',
            'code': 'NIGHTTRAIN',
            'requires_allocation': False,
            'request_unit': 'hour',
            'unit_of_measure': 'hour',
            'count_as': 'working_time',
        })

    def test_working_time_in_hours_covers_the_night(self):
        working_time = self._working_time_type()
        leave = self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': working_time.id,
            'request_date_from': date(2026, 6, 9),
            'request_date_to': date(2026, 6, 9),
        })
        self.assertRecordValues(leave, [
            {'date_from': datetime(2026, 6, 9, 20), 'date_to': datetime(2026, 6, 10, 4), 'number_of_hours': 8.0},
        ])
        six_hours = self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': working_time.id,
            'request_date_from': date(2026, 6, 10),
            'request_date_to': date(2026, 6, 10),
            'number_of_hours': 6,
        })
        self.assertRecordValues(six_hours, [{
            'request_date_to': date(2026, 6, 10),
            'date_from': datetime(2026, 6, 10, 20),
            'date_to': datetime(2026, 6, 11, 2),
        }])

    def test_edit_night_request_end(self):
        working_time = self._working_time_type()
        leave = self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': working_time.id,
            'request_date_from': date(2026, 6, 9),
            'request_date_to': date(2026, 6, 9),
            'request_duration': 'specific',
            'request_hour_from': 20,
            'request_hour_to': 28,
        })
        leave._move_validate_leave_to_confirm()
        with Form(leave.with_context(tz='UTC'), view='hr_holidays.hr_leave_view_form_manager') as form:
            form.request_date_hour_to = datetime(2026, 6, 10, 2)
        self.assertRecordValues(leave, [{
            'request_date_from': date(2026, 6, 9),
            'request_date_to': date(2026, 6, 9),
            'request_hour_from': 20,
            'request_hour_to': 26,
            'date_from': datetime(2026, 6, 9, 20),
            'date_to': datetime(2026, 6, 10, 2),
            'number_of_hours': 6,
        }])
        leave.with_context(tz='UTC').write({'request_date_hour_from': datetime(2026, 6, 10, 0)})
        self.assertRecordValues(leave, [{
            'request_date_from': date(2026, 6, 9),
            'request_hour_from': 24,
            'date_from': datetime(2026, 6, 10, 0),
            'number_of_hours': 2,
        }])
        Leave = self.env['hr.leave'].with_context(tz='UTC')
        self.assertIn(leave, Leave.search([
            ('request_date_hour_from', '=', datetime(2026, 6, 10, 0)),
            ('request_date_hour_to', '=', datetime(2026, 6, 10, 2)),
        ]))
        self.assertIn(leave, Leave.search([
            ('request_date_hour_from', '<', datetime(2026, 6, 10, 3)),
            ('request_date_hour_to', '>', datetime(2026, 6, 10, 1)),
        ]))

    def test_working_time_on_a_day_off_keeps_its_average_duration(self):
        working_time = self._working_time_type()
        leave = self.env['hr.leave'].create({
            'employee_id': self.employee.id,
            'work_entry_type_id': working_time.id,
            'request_date_from': date(2026, 6, 13),
            'request_date_to': date(2026, 6, 13),
        })
        self.assertRecordValues(leave, [{
            'date_from': datetime(2026, 6, 13, 16),
            'date_to': datetime(2026, 6, 13, 23, 59, 59, 999999),
            'number_of_hours': 8,
        }])

    def test_working_time_fits_after_midnight_on_the_same_shift(self):
        working_time = self._working_time_type()
        vals = {
            'employee_id': self.employee.id,
            'work_entry_type_id': working_time.id,
            'request_date_from': date(2026, 6, 9),
            'request_date_to': date(2026, 6, 9),
        }
        self.env['hr.leave'].create({**vals, 'request_hour_from': 20, 'request_hour_to': 26})
        leave = self.env['hr.leave'].create({**vals, 'number_of_hours': 2})
        self.assertRecordValues(leave, [{
            'date_from': datetime(2026, 6, 10, 2),
            'date_to': datetime(2026, 6, 10, 4),
            'number_of_hours': 2,
        }])
