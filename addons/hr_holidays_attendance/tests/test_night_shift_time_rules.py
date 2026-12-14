# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('-at_install', 'post_install')
class TestNightShiftTimeRules(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.country_id = cls.env.ref('base.us')
        cls.env['hr.time.rule'].search([]).write({'active': False})
        cls.overtime_type = cls.env.ref('hr_work_entry.l10n_us_work_entry_type_overtime')
        cls.env['hr.time.rule'].create({
            'name': 'Overtime',
            'calendar_source': 'employee',
            'quantity_period': 'day',
            'work_entry_type_id': cls.overtime_type.id,
            'condition_work_entry_type_ids': [cls.env.ref('hr_work_entry.generic_work_entry_type_attendance').id],
        })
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
            'work_entry_source': 'attendance',
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
            'wage': 3000,
        })

    def test_night_overtime_on_its_shift_day(self):
        self.env['hr.attendance'].create([{
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, 23, 20),
            'check_out': datetime(2026, 11, 24, 6),
        }, {
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, 24, 18),
            'check_out': datetime(2026, 11, 25, 3, 15),
        }])
        work = self.env['hr.work.entry.type'].browse(self.employee.version_id._get_default_work_entry_type_id()).code
        self.assertEqual(sorted(
            (vals['date'], round(vals['duration'], 2), vals['work_entry_type_id'].code)
            for vals in self.employee.version_id.generate_work_entries(date(2026, 11, 23), date(2026, 11, 25))
        ), [
            (date(2026, 11, 23), 8.0, work),
            (date(2026, 11, 24), 3.25, self.overtime_type.code),
            (date(2026, 11, 24), 8.0, work),
            (date(2026, 11, 25), 8.0, work),
        ])

    def test_night_attendance_replaces_only_its_shift(self):
        version = self.employee.version_id
        version.work_entry_source = False
        attendance = self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, 23, 20),
            'check_out': datetime(2026, 11, 24, 4),
        })
        attendance.state = 'validated'

        def hours_by_day(first_day, last_day):
            hours = {}
            for vals in version.generate_work_entries(first_day, last_day):
                hours[vals['date']] = hours.get(vals['date'], 0.0) + round(vals['duration'], 2)
            return hours

        monday, tuesday = date(2026, 11, 23), date(2026, 11, 24)
        self.assertEqual(hours_by_day(monday, tuesday), {monday: 8.0, tuesday: 8.0})
        attendance.check_out = datetime(2026, 11, 24, 6)
        together = hours_by_day(monday, tuesday)
        self.assertEqual(together[monday], 8.0)
        self.assertEqual({**hours_by_day(monday, monday), **hours_by_day(tuesday, tuesday)}, together)

    def test_night_partly_off_has_no_overtime(self):
        off_type = self.env['hr.work.entry.type'].create({
            'name': 'Night Off', 'code': 'NIGHTOFF', 'count_as': 'absence', 'request_unit': 'hour',
        })
        self.env['resource.calendar.leaves'].create({
            'name': 'First hours off',
            'resource_id': self.employee.resource_id.id,
            'work_entry_type_id': off_type.id,
            'date_from': datetime(2026, 11, 23, 20),
            'date_to': datetime(2026, 11, 24, 2),
        })
        self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, 24, 2),
            'check_out': datetime(2026, 11, 24, 4),
        })
        work = self.env['hr.work.entry.type'].browse(self.employee.version_id._get_default_work_entry_type_id())
        self.assertEqual(sorted(
            (vals['date'], round(vals['duration'], 2), vals['work_entry_type_id'].code)
            for vals in self.employee.version_id.generate_work_entries(date(2026, 11, 23), date(2026, 11, 23))
        ), [(date(2026, 11, 23), 2.0, work.code), (date(2026, 11, 23), 6.0, off_type.code)])

    def test_weekly_overtime_keeps_the_last_night_in_its_week(self):
        self.env['hr.time.rule'].search([]).write({'active': False})
        self.env['hr.time.rule'].create({
            'name': 'Weekly Overtime',
            'calendar_source': 'employee',
            'quantity_period': 'week',
            'week_start': '5',
            'work_entry_type_id': self.overtime_type.id,
            'condition_work_entry_type_ids': [self.env.ref('hr_work_entry.generic_work_entry_type_attendance').id],
        })
        self.env['hr.attendance'].create([{
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, day, 18 if day == 23 else 20),
            'check_out': datetime(2026, 11, day + 1, 4),
        } for day in range(23, 28)])
        work = self.env['hr.work.entry.type'].browse(self.employee.version_id._get_default_work_entry_type_id())
        self.assertEqual(sorted(
            (vals['date'], round(vals['duration'], 2), vals['work_entry_type_id'].code)
            for vals in self.employee.version_id.generate_work_entries(date(2026, 11, 21), date(2026, 11, 28))
        ), [
            (date(2026, 11, 23), 2.0, self.overtime_type.code),
            *((date(2026, 11, day), 8.0, work.code) for day in range(23, 28)),
        ])

    def test_work_entries_after_a_change_to_a_day_schedule(self):
        calendar = self.env['resource.calendar'].create({
            'name': 'Four hour days',
            'attendance_ids': [
                Command.create({'dayofweek': str(day), 'hour_from': 8, 'hour_to': 12})
                for day in range(5)
            ],
        })
        tuesday, wednesday = date(2026, 11, 24), date(2026, 11, 25)
        version = self.employee.create_version({'date_version': tuesday, 'resource_calendar_id': calendar.id})
        self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 11, 24, 20),
            'check_out': datetime(2026, 11, 25, 6),
        })
        work = self.env['hr.work.entry.type'].browse(version._get_default_work_entry_type_id())
        self.assertEqual(sorted(
            (vals['date'], round(vals['duration'], 2), vals['work_entry_type_id'].code)
            for vals in version.generate_work_entries(tuesday, wednesday)
        ), [
            (tuesday, 4.0, work.code),
            (wednesday, 2.0, self.overtime_type.code),
            (wednesday, 4.0, work.code),
        ])
