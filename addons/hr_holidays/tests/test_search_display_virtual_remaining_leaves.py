from odoo.tests import TransactionCase
from datetime import date
from freezegun import freeze_time


class TestSearchDisplayVirtualRemainingLeaves(TransactionCase):
    @freeze_time('2026-12-01')
    def test_search_display_virtual_remaining_leaves(self):
        employee = self.env['hr.employee'].create({'name': 'Accrual Employee'})
        work_entry_type_1 = self.env["hr.work.entry.type"].create({
            "name": "test type 1",
            "code": "TEST_TYPE_1",
        })
        work_entry_type_2 = self.env["hr.work.entry.type"].create({
                    "name": "test type 2",
                    "code": "TEST_TYPE_2",
                })
        self.env["hr.leave.allocation"].create(
            [
                {
                    "date_from": date(2026, 1, 1),
                    "work_entry_type_id": work_entry_type_1.id,
                    "employee_id": employee.id,
                    "number_of_days": 100,
                },
                {
                    "date_from": date(2026, 1, 1),
                    "work_entry_type_id": work_entry_type_1.id,
                    "employee_id": employee.id,
                    "number_of_days": 10,
                },
            ])
        valid_work_entry_type = self.env["hr.work.entry.type"].with_context(employee_id=employee.id).search(
            [("id", "in", [work_entry_type_1.id, work_entry_type_2.id]),
             ("display_virtual_remaining_leaves", ">", 10)])
        self.assertEqual(valid_work_entry_type, work_entry_type_1)
