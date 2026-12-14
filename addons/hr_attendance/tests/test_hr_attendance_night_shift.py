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
