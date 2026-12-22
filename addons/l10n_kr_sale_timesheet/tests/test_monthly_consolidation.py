# Part of Odoo. See LICENSE file for full copyright and licensing details.
from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nKrSaleTimesheetMonthlyConsolidation(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('kr')
    def setUpClass(cls):
        cls.startClassPatcher(freeze_time('2026-12-15'))
        super().setUpClass()
        cls.env.user.group_ids |= (
            cls.env.ref('sales_team.group_sale_salesman')
            + cls.env.ref('hr.group_hr_user')
            + cls.env.ref('project.group_project_manager')
            + cls.env.ref('hr_timesheet.group_hr_timesheet_approver')
        )
        tax_10 = cls.env['account.chart.template'].ref('l10n_kr_Sales_10')
        cls.consulting = cls.env['product.product'].create({
            'name': "Consulting",
            'type': 'service',
            'invoice_policy': 'delivery',
            'service_type': 'timesheet',
            'service_tracking': 'task_in_project',
            'uom_id': cls.env.ref('uom.product_uom_hour').id,
            'taxes_id': [Command.set(tax_10.ids)],
        })
        cls.setup_fee = cls.env['product.product'].create({
            'name': "Setup fee",
            'type': 'service',
            'invoice_policy': 'order',
            'taxes_id': [Command.set(tax_10.ids)],
        })
        cls.employee = cls.env['hr.employee'].create({'name': "Employee"})

    def setUp(self):
        super().setUp()
        self.consulting_order = self._create_order(self.consulting, 50)
        self.other_order = self._create_order(self.setup_fee, 1)

    def _create_order(self, product, quantity):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({'product_id': product.id, 'product_uom_qty': quantity})],
        })
        order.action_confirm()
        return order

    def _log_hours(self, hours, date):
        task = self.consulting_order.tasks_ids
        return self.env['account.analytic.line'].create({
            'name': "Work",
            'task_id': task.id,
            'project_id': task.project_id.id,
            'employee_id': self.employee.id,
            'unit_amount': hours,
            'date': date,
        })

    def _wizard_model(self):
        orders = self.consulting_order + self.other_order
        return self.env['sale.advance.payment.inv'].with_context(active_model='sale.order', active_ids=orders.ids)

    def _invoice(self, supply_up_to):
        wizard = self._wizard_model().create({'l10n_kr_supply_up_to': supply_up_to})
        return wizard._create_invoices(wizard.sale_order_ids)

    def _has_warning(self, supply_up_to):
        wizard = Form(self._wizard_model())
        wizard.l10n_kr_supply_up_to = supply_up_to
        return wizard.l10n_kr_has_uninvoiced_previous_supply

    def test_timesheets_invoiced_up_to_supply_date(self):
        october_timesheet = self._log_hours(2, '2026-10-15')
        november_timesheet = self._log_hours(3, '2026-11-10')
        december_timesheet = self._log_hours(5, '2026-12-03')

        invoice = self._invoice('2026-11-30')

        self.assertRecordValues(invoice, [{'invoice_date': fields.Date.to_date('2026-11-30')}])
        self.assertRecordValues(invoice.invoice_line_ids, [
            {'sale_line_ids': self.consulting_order.order_line.ids, 'quantity': 5},
            {'sale_line_ids': self.other_order.order_line.ids, 'quantity': 1},
        ])
        self.assertEqual((october_timesheet + november_timesheet).reinvoice_move_id, invoice)
        self.assertFalse(december_timesheet.reinvoice_move_id)
        self.assertRecordValues(self.consulting_order.order_line, [{'qty_invoiced': 5, 'qty_to_invoice': 5}])

    def test_warning_uninvoiced_previous_months(self):
        self._log_hours(2, '2026-10-15')
        self._log_hours(3, '2026-11-10')

        self.assertTrue(self._has_warning('2026-11-30'))
        self.assertFalse(self._has_warning('2026-10-31'))

        self._invoice('2026-10-31')
        self.assertFalse(self._has_warning('2026-11-30'))
