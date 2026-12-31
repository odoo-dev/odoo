# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64

from dateutil.relativedelta import relativedelta

from odoo import fields, tools
from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.hr.tests.common import TestHrCommon


class TestHrEmployee(TestHrCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.res_users_without_hr_right = mail_new_test_user(
            cls.env,
            email='nhr@example.com',
            login='nhr',
            groups='base.group_user,base.group_partner_manager',
            name='No HR Right',
        )

    def test_access_related_field_to_hr_employee(self):
        # Check if a related field related to hr_employee is accessible.
        self.env['hr.employee.public'].with_user(self.res_users_without_hr_right).search([("email", "!=", False)])

    def test_access_search_on_users_department(self):
        dep = self.env['hr.department'].create({'name': 'test'})
        emp = self.env['hr.employee'].create({'department_id': dep.id, 'name': 'Joe'})
        # the search can be performed on the user (without access error)
        User = self.env['res.users'].with_user(self.res_users_without_hr_right)
        User.search([('employee_id.department_id', '=', dep.id)])
        # the search on the resource should find the user
        res = self.env['resource.resource'].with_user(self.res_users_without_hr_right)
        res = res.search([('employee_id.department_id', '=', dep.id)])
        self.assertIn(emp.resource_id, res, "Resource should be found")

    def test_read_employee_without_version_access(self):
        """ Users who can read an employee but not its version can read its public fields, not the private ones. """
        manager, coach = self.env['hr.employee'].create([{'name': 'Manager'}, {'name': 'Coach'}])
        department = self.env['hr.department'].create({'name': 'test'})
        employee, other_employee = self.env['hr.employee'].create([{
            'name': name,
            'department_id': department.id,
            'parent_id': manager.id,
            'coach_id': coach.id,
        } for name in ('Joe', 'Jane')])
        # this employee moved to a company the users cannot access, only its previous version is in their company
        employee.create_version({'date_version': fields.Date.today() - relativedelta(months=1)})
        employee.current_version_id.company_id = self.env['res.company'].create({'name': 'Other company'})
        system_user = mail_new_test_user(self.env, login='system', groups='base.group_user,base.group_system')
        hr_user = mail_new_test_user(self.env, login='hr', groups='base.group_user,hr.group_hr_user')

        for user, readable_versions in [
            (system_user, self.env['hr.version']),
            (hr_user, other_employee.version_id),
        ]:
            with self.subTest(user=user.login):
                self.env.invalidate_all()
                employees = (employee + other_employee).with_user(user)
                self.assertTrue(employees.has_access('read'))
                self.assertEqual(employees.version_id._filtered_access('read'), readable_versions)
                for record in employees:
                    self.assertEqual(record.department_id, department)
                    self.assertEqual(record.parent_id, manager)
                    self.assertEqual(record.coach_id, coach)
                self.env.invalidate_all()
                self.assertEqual(employees.read(['department_id'], load=''), [
                    {'id': record.id, 'department_id': department.id} for record in employees
                ])
                with self.assertRaises(AccessError):
                    employees[0].read(['department_id', 'private_city'])

    def test_read_group_private_fields(self):
        dep = self.env['hr.department'].create({'name': 'test'})
        manager = self.env['hr.employee'].create({'name': 'Manager', 'private_email': 'manager@example.com'})
        self.env['hr.employee'].create({
            'name': 'Joe',
            'department_id': dep.id,
            'parent_id': manager.id,
            'private_email': 'joe@example.com',
            'identification_id': '123456',
            'wage': 5000,
        })
        Employee = self.env['hr.employee'].with_user(self.res_users_without_hr_right)
        self.assertEqual(
            Employee._read_grouping_sets([('department_id', '=', dep.id)], [['department_id']], ['__count']),
            [[(dep, 1)]],
        )
        for groupby, aggregates in [
            (['name'], ['wage:sum']),
            (['private_email'], ['__count']),
            (['identification_id'], ['__count']),
            (['parent_id.private_email'], ['__count']),
            (['version_id'], ['__count']),
        ]:
            with self.subTest(groupby=groupby, aggregates=aggregates):
                with self.assertRaises(AccessError):
                    Employee.web_read_group([], groupby, aggregates)
                with self.assertRaises(AccessError):
                    Employee.formatted_read_grouping_sets([], [groupby], aggregates)

    def test_resource_avatar_without_hr_right(self):
        with tools.file_open("base/static/img/avatar.png", "rb") as f:
            image = base64.b64encode(f.read()).decode()
        emp = self.env["hr.employee"].create({"name": "Joe", "image_1920": image})
        resource = emp.resource_id.with_user(self.res_users_without_hr_right)
        self.assertEqual(resource.avatar_128, emp.avatar_128)
