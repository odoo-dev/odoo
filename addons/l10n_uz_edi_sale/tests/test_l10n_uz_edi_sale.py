# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nUzEdiSale(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('uz')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('sales_team.group_sale_salesman')
        cls.product_a.invoice_policy = 'order'

    def _create_order(self, contract_number, contract_date):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'l10n_uz_edi_contract_number': contract_number,
            'l10n_uz_edi_contract_date': contract_date,
            'order_line': [Command.create({'product_id': self.product_a.id})],
        })
        order.action_confirm()
        return order

    def test_contract_on_invoice(self):
        invoice = self._create_order('C-7', '2026-02-01')._create_invoices()
        self.assertRecordValues(invoice, [{
            'l10n_uz_edi_contract_number': 'C-7',
            'l10n_uz_edi_contract_date': fields.Date.to_date('2026-02-01'),
        }])

    def test_group_orders_by_contract(self):
        orders = self._create_order('C-1', '2026-01-10') + self._create_order('C-2', '2026-01-10')
        with self.assertRaisesRegex(UserError, 'different contracts'):
            orders._create_invoices()
        self.assertEqual(len(orders._create_invoices(grouped=True)), 2)

        orders = self._create_order('C-3', '2026-01-10') + self._create_order('C-3', '2026-01-10')
        invoice = orders._create_invoices()
        self.assertRecordValues(invoice, [{'l10n_uz_edi_contract_number': 'C-3'}])
