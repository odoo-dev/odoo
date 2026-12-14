# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime

from odoo import Command
from odoo.tests import TransactionCase, freeze_time, tagged


@tagged('post_install', '-at_install')
class TestAttendanceNightShift(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['hr.time.rule'].search([]).write({'active': False})
        cls.env.company.attendance_validation_tolerance = 0
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Nights',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': 20, 'hour_to': 4})
                for day in range(5)
            ],
        })
        cls.employee, cls.absent_employee = cls.env['hr.employee'].create([{
            'name': name,
            'tz': 'Europe/Brussels',
            'resource_calendar_id': cls.calendar.id,
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
            'wage': 3000,
            'work_entry_source': 'attendance',
        } for name in ('Night Worker', 'Absent Night Worker')])

    def _night(self, day, check_in_hour=18, check_out_hour=2, employee=None):
        return self.env['hr.attendance'].create({
            'employee_id': (employee or self.employee).id,
            'check_in': datetime(2026, 6, day, check_in_hour, 0),
            'check_out': datetime(2026, 6, day + 1, check_out_hour, 0),
        })

    def _employee_with_adjacent_version_shifts(self):
        night_calendar = self.env['resource.calendar'].create({
            'name': 'Monday night',
            'attendance_ids': [Command.create({'dayofweek': '0', 'hour_from': 20, 'hour_to': 4})],
        })
        day_calendar = self.env['resource.calendar'].create({
            'name': 'Tuesday early morning',
            'attendance_ids': [Command.create({'dayofweek': '1', 'hour_from': 0, 'hour_to': 8})],
        })
        employee = self.env['hr.employee'].create({
            'name': 'Changing Shift Worker',
            'tz': 'UTC',
            'resource_calendar_id': night_calendar.id,
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
            'wage': 3000,
            'work_entry_source': 'attendance',
        })
        employee.create_version({
            'date_version': date(2026, 6, 9),
            'resource_calendar_id': day_calendar.id,
        })
        return employee

    def test_night_expects_its_whole_shift(self):
        monday = self._night(8)
        tuesday = self._night(9, check_out_hour=4)
        self.assertRecordValues(monday | tuesday, [
            {'date': date(2026, 6, 8), 'worked_hours': 8.0, 'expected_hours': 8.0, 'overtime_hours': 0.0},
            {'date': date(2026, 6, 9), 'worked_hours': 10.0, 'expected_hours': 8.0, 'overtime_hours': 2.0},
        ])

    def test_night_on_time_has_no_issue(self):
        on_time = self._night(9)
        late_and_early = self._night(10, check_in_hour=19, check_out_hour=1)
        self.assertRecordValues(on_time | late_and_early, [
            {'is_late_check_in': False, 'is_early_check_out': False},
            {'is_late_check_in': True, 'is_early_check_out': True},
        ])

    def test_check_in_after_midnight_belongs_to_the_night(self):
        late, next_day = self.env['hr.attendance'].create([{
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 6, 9, 23, 0),
            'check_out': datetime(2026, 6, 10, 1, 0),
        }, {
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 6, 10, 3, 0),
            'check_out': datetime(2026, 6, 10, 4, 0),
        }])
        self.assertRecordValues(late | next_day, [
            {'date': date(2026, 6, 9), 'expected_hours': 8.0, 'overtime_hours': -6.0, 'is_late_check_in': True},
            {'date': date(2026, 6, 10), 'expected_hours': 8.0, 'overtime_hours': -7.0, 'is_late_check_in': False},
        ])

    def test_contract_keeps_its_first_and_last_whole_nights(self):
        employee = self.env['hr.employee'].create({
            'name': 'Short Night Worker',
            'tz': 'Europe/Brussels',
            'resource_calendar_id': self.calendar.id,
            'date_version': date(2026, 6, 9),
            'contract_date_start': date(2026, 6, 9),
            'contract_date_end': date(2026, 6, 12),
            'wage': 3000,
        })
        first = self._night(9, check_out_hour=2, employee=employee)
        last = self._night(12, check_out_hour=2, employee=employee)
        self.assertRecordValues(first | last, [
            {'expected_hours': 8.0, 'overtime_hours': 0.0},
            {'expected_hours': 8.0, 'overtime_hours': 0.0},
        ])

    def test_partial_leave_keeps_the_rest_of_the_night(self):
        self.env['resource.calendar.leaves'].create({
            'name': 'First hours off',
            'resource_id': self.employee.resource_id.id,
            'date_from': datetime(2026, 6, 8, 18, 0),
            'date_to': datetime(2026, 6, 9, 0, 0),
        })
        attendance = self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 6, 9, 0, 0),
            'check_out': datetime(2026, 6, 9, 2, 0),
        })
        self.assertRecordValues(attendance, [{'date': date(2026, 6, 8), 'expected_hours': 2.0, 'overtime_hours': 0.0}])

    def test_adjacent_shifts_on_different_versions_expect_hours_on_each_day(self):
        employee = self._employee_with_adjacent_version_shifts()
        attendances = self.env['hr.attendance'].create([{
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 8, 20),
            'check_out': datetime(2026, 6, 9, 4),
        }, {
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 9, 4),
            'check_out': datetime(2026, 6, 9, 8),
        }])
        self.assertRecordValues(attendances, [
            {'date': date(2026, 6, 8), 'worked_hours': 8.0, 'expected_hours': 8.0, 'overtime_hours': 0.0},
            {'date': date(2026, 6, 9), 'worked_hours': 4.0, 'expected_hours': 4.0, 'overtime_hours': 0.0},
        ])

    def test_check_in_uses_latest_of_three_schedules(self):
        employee = self._employee_with_adjacent_version_shifts()
        employee.create_version({
            'date_version': date(2026, 6, 10),
            'resource_calendar_id': self.calendar.id,
        })
        attendance = self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 11, 2),
            'check_out': datetime(2026, 6, 11, 3),
        })
        self.assertEqual(attendance.date, date(2026, 6, 10))

    @freeze_time('2026-06-10 12:00:00')
    def test_adjacent_shift_without_check_in_is_detected_as_absence(self):
        employee = self._employee_with_adjacent_version_shifts()
        self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 8, 20),
            'check_out': datetime(2026, 6, 9, 4),
        })
        self.env['hr.attendance'].with_context(lastcall=datetime(2026, 6, 9))._cron_absence_detection()
        technical = self.env['hr.attendance'].search([
            ('employee_id', '=', employee.id), ('date', '=', date(2026, 6, 9)), ('in_mode', '=', 'technical'),
        ])
        self.assertRecordValues(technical, [{
            'check_in': datetime(2026, 6, 9, 4),
            'date': date(2026, 6, 9),
            'expected_hours': 4.0,
            'overtime_hours': -4.0,
        }])

    def test_schedule_line_edit_keeps_recorded_attendances(self):
        attendance = self._night(8)
        attendance.state = 'validated'
        self.env.flush_all()
        self.calendar.attendance_ids.filtered(lambda line: line.dayofweek == '0').hour_to = 5
        self.assertRecordValues(attendance, [{
            'date': date(2026, 6, 8), 'expected_hours': 8.0, 'overtime_hours': 0.0, 'state': 'validated',
        }])

    def test_retroactive_version_schedule_change_reassigns_shift_day(self):
        day_calendar = self.env['resource.calendar'].create({
            'name': 'Day schedule',
            'attendance_ids': [Command.create({'dayofweek': '1', 'hour_from': 8, 'hour_to': 16})],
        })
        employee = self.env['hr.employee'].create({
            'name': 'Changing schedule', 'tz': 'UTC',
            'resource_calendar_id': day_calendar.id,
            'date_version': date(2026, 1, 1), 'contract_date_start': date(2026, 1, 1),
            'wage': 3000,
        })
        attendance = self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 9, 2),
            'check_out': datetime(2026, 6, 9, 3),
        })
        afternoon = self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': datetime(2026, 6, 9, 14),
            'check_out': datetime(2026, 6, 9, 15),
        })
        self.assertEqual(attendance.date, date(2026, 6, 9))
        employee.version_id.resource_calendar_id = self.calendar
        self.assertRecordValues(attendance | afternoon, [
            {'date': date(2026, 6, 8), 'day_of_date': '0', 'expected_hours': 8.0},
            {'date': date(2026, 6, 9), 'day_of_date': '1', 'expected_hours': 8.0},
        ])

    @freeze_time('2026-06-14 06:00:00')
    def test_absence_on_the_night_it_starts(self):
        self._night(12)
        self._night(11, employee=self.absent_employee)
        self.env['hr.attendance'].with_context(lastcall=datetime(2026, 6, 12, 6))._cron_absence_detection()
        technical = self.env['hr.attendance'].search([
            ('employee_id', 'in', (self.employee | self.absent_employee).ids), ('in_mode', '=', 'technical'),
        ])
        self.assertRecordValues(technical, [{
            'employee_id': self.absent_employee.id,
            'check_in': datetime(2026, 6, 12, 18, 0),
            'date': date(2026, 6, 12),
            'overtime_hours': -8.0,
        }])
