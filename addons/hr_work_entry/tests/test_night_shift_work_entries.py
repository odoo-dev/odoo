# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('-at_install', 'post_install')
class TestNightShiftWorkEntries(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.country_id = cls.env.ref('base.us')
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

    def _entries(self, date_from, date_to):
        return sorted(
            (vals['date'], round(vals['duration'], 2), vals['work_entry_type_id'].code)
            for vals in self.employee.version_id.generate_work_entries(date_from, date_to)
        )

    def test_nights_are_paid_on_the_day_they_start(self):
        self.env['resource.calendar.leaves'].create({
            'name': 'Holiday',
            'date_from': datetime(2026, 12, 30),
            'date_to': datetime(2026, 12, 30, 23, 59, 59),
        })
        work = self.env['hr.work.entry.type'].browse(self.employee.version_id._get_default_work_entry_type_id()).code
        holiday = '006.00'
        self.assertEqual(self._entries(date(2026, 12, 28), date(2026, 12, 31)), [
            (date(2026, 12, 28), 8.0, work),
            (date(2026, 12, 29), 8.0, work),
            (date(2026, 12, 30), 8.0, holiday),
            (date(2026, 12, 31), 8.0, work),
        ])
        self.assertEqual(self._entries(date(2027, 1, 1), date(2027, 1, 3)), [
            (date(2027, 1, 1), 8.0, work),
        ])
