from lxml import html

from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.project.tests.test_project_sharing import TestProjectSharingCommon
from odoo.addons.sale_timesheet.tests.common import TestCommonSaleTimesheet


@tagged('post_install', '-at_install')
class TestPortalSaleTimesheet(HttpCase, TestProjectSharingCommon, TestCommonSaleTimesheet):

    def test_sale_timesheet_linked_to_draft_sol_portal(self):
        """
        This test ensure that timesheets that are linked to a sol in draft are not displayed in the portal views.
        """
        timesheet_domain = self.env['account.analytic.line'].with_user(self.user_portal)._timesheet_get_portal_domain()
        sale_order = self.env['sale.order'].create({
            'partner_id': self.user_portal.partner_id.id,
            'partner_invoice_id': self.user_portal.partner_id.id,
            'partner_shipping_id': self.user_portal.partner_id.id,
        })
        so_line_order_no_task = self.env['sale.order.line'].create({
            'product_id': self.product_order_timesheet1.id,
            'product_uom_qty': 10,
            'order_id': sale_order.id,
        })
        self.task_portal.sale_line_id = so_line_order_no_task.id
        timesheet_entry = self.env['account.analytic.line'].create({
            'name': 'Timesheet',
            'project_id': self.project_portal.id,
            'task_id': self.task_portal.id,
            'employee_id': self.employee_user.id,
        })

        timesheets = self.env['account.analytic.line'].search(timesheet_domain)
        self.assertIn(timesheet_entry.id, timesheets.ids,
                      "Portal user should see the timesheet when its sol is not set.")

        timesheet_entry.so_line = so_line_order_no_task.id
        timesheets = self.env['account.analytic.line'].search(timesheet_domain)
        self.assertNotIn(timesheet_entry.id, timesheets.ids,
                      "Portal user should not see the timesheet when its sol is in draft.")

        sale_order.action_confirm()
        timesheets = self.env['account.analytic.line'].search(timesheet_domain)
        self.assertIn(timesheet_entry.id, timesheets.ids,
                      "Portal user should see the timesheet when its sol is not in draft.")

    def test_portal_timesheet_download_groupby_so_line(self):
        """ The timesheets are grouped by sales order item by default on the portal, and so is the PDF. """
        sale_order = self.env['sale.order'].create({
            'partner_id': self.user_portal.partner_id.id,
            'order_line': [Command.create({'product_id': self.product_order_timesheet1.id, 'product_uom_qty': 10})],
        })
        sale_order.action_confirm()
        so_line = sale_order.order_line
        self.env['account.analytic.line'].create([{
            'name': name,
            'project_id': self.project_portal.id,
            'task_id': self.task_portal.id,
            'employee_id': self.employee_user.id,
            'unit_amount': 1,
            'so_line': line_id,
            'is_so_line_edited': True,
        } for name, line_id in [('billed work', so_line.id), ('other work', False)]])

        self.authenticate(self.user_portal.login, self.user_portal.login)
        page = html.fromstring(self.url_open('/my/timesheets').content)
        download_url = page.xpath("//a[contains(@href, '/my/timesheets/download')]/@href")[0]
        self.assertIn('groupby=so_line', download_url)

        report = html.fromstring(self.url_open(download_url).content)
        headings = [' '.join(heading.text_content().split()) for heading in report.xpath('//h4')]
        self.assertEqual(headings, [f'Sales Order Item: {so_line.sudo().display_name}', 'Sales Order Item: None'])
        self.assertFalse(report.xpath('//h5'), "The sales order item is only in the heading of the group.")
