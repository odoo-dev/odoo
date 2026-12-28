# Part of Odoo. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account_payment.tests.common import AccountPaymentCommon
from odoo.addons.point_of_sale.tests.test_pos_accounting import TestPosAccounting


@tagged('post_install', '-at_install')
class TestPosOnlinePaymentAccounting(AccountPaymentCommon, TestPosAccounting):

    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.online_pm = cls.env['pos.payment.method'].create({
            'name': 'Online',
            'type': 'online',
            'online_payment_provider_ids': [Command.set(cls.provider.ids)],
        })
        cls.pos_config.payment_method_ids += cls.online_pm
        cls.public_partner = cls.env.ref('base.public_partner')
        cls.cashier = new_test_user(cls.env, 'op_cashier', groups='base.group_user,point_of_sale.group_pos_user')

    def _create_order(self, partner=None, to_invoice=False, cash=0):
        """ Create a draft order of 10.60, with an optional cash payment. """
        order = self.create_pos_order(
            products=[[self.product_6, {}]],
            extra_data={'partner_id': partner and partner.id, 'to_invoice': to_invoice},
        )
        if cash:
            order.add_payment({'pos_order_id': order.id, 'amount': cash, 'payment_method_id': self.cash_pm.id})
        return order

    def _pay_online(self, order, amount, partner=None, company=None):
        """ Process an online payment like the confirmation page does. """
        tx = self._create_transaction(
            'direct',
            reference=f'OP-{order.id}-{amount}',
            amount=amount,
            currency_id=order.currency_id.id,
            partner_id=(partner or order.partner_id or self.public_partner).id,
            pos_order_id=order.id,
            state='done',
        )
        self._clear_cache()
        tx.with_context(
            payment_safe_write=True,
            allowed_company_ids=(company or order.company_id).ids,
        )._process_pos_online_payment()
        return tx.payment_id

    def _clear_cache(self):
        # Values cached by a superuser would hide missing access rights
        self.env.flush_all()
        self.env.invalidate_all()

    def _close_session_as_cashier(self, session):
        cash_amount = session.get_closing_control_data()['default_cash_details']['payment_amount']
        self._clear_cache()
        session.with_user(self.cashier).close_session_from_ui({self.cash_pm.id: cash_amount})
        self.assertEqual(session.state, 'closed')

    def _get_transfer_lines(self):
        return self.env['account.move.line'].search([('name', '=', 'Online Payment Transfer')], order='id')

    def _assert_no_open_receivable(self):
        journals = self.pos_config.journal_id + self.pos_config.closing_journal_id + self.provider.journal_id + self.cash_journal
        receivable_lines = self.env['account.move.line'].search([
            ('journal_id', 'in', journals.ids),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
        ])
        self.assertTrue(receivable_lines)
        self.assertFalse(receivable_lines.filtered(lambda line: not line.reconciled))

    def test_invoice_paid_online(self):
        self.open_pos_session()
        order = self._create_order(self.partner_1, to_invoice=True)
        payment = self._pay_online(order, 10.6)

        invoice = order.account_move
        self.assertEqual(order.state, 'paid')
        self.assertEqual(invoice.payment_state, invoice._get_invoice_in_payment_state())
        self.assertEqual(invoice.reconciled_payment_ids, payment)
        self.assertFalse(self._get_transfer_lines())
        self._assert_no_open_receivable()

    def test_invoice_paid_online_by_another_customer(self):
        self.open_pos_session()
        order = self._create_order(self.partner_1, to_invoice=True)
        self._pay_online(order, 4, partner=self.partner_2)
        self._pay_online(order, 6.6)

        self.assertEqual(order.account_move.amount_residual, 0)
        self.assertRecordValues(self._get_transfer_lines(), [
            {'partner_id': self.partner_2.id, 'balance': 4, 'reconciled': True},
            {'partner_id': self.partner_1.id, 'balance': -4, 'reconciled': True},
        ])
        self._assert_no_open_receivable()

    def test_closing_transfers_only_online_part(self):
        """ Cash and invoiced orders are not transferred, even when customers have different receivable accounts. """
        self.partner_2.property_account_receivable_id = self.copy_account(self.partner_2.property_account_receivable_id)
        session = self.open_pos_session()
        self._pay_online(self._create_order(self.partner_1, to_invoice=True), 10.6)
        self._pay_online(self._create_order(cash=4), 6.6)
        self._pay_online(self._create_order(self.partner_2), 10.6)
        self._close_session_as_cashier(session)

        transfer_lines = self._get_transfer_lines()
        self.assertRecordValues(transfer_lines, [
            {'partner_id': self.partner_2.id, 'balance': 10.6, 'reconciled': True},
            {'partner_id': self.public_partner.id, 'balance': 6.6, 'reconciled': True},
            {'partner_id': self.pos_config.default_partner_id.id, 'balance': -17.2, 'reconciled': True},
        ])
        self.assertEqual(transfer_lines.journal_id, self.pos_config.closing_journal_id)
        self._assert_no_open_receivable()

    def test_daily_closing_twice(self):
        """ Each closing only transfers the payments of its own orders. """
        self.open_pos_session()
        for _day in range(2):
            self._pay_online(self._create_order(self.partner_1), 10.6)
            self.simulate_cron_trigger()

        self.assertEqual(self._get_transfer_lines().mapped('balance'), [10.6, -10.6, 10.6, -10.6])
        self._assert_no_open_receivable()

    def test_anonymous_order_invoiced_by_cashier(self):
        self.open_pos_session()
        order = self._create_order()
        self._pay_online(order, 10.6)
        order.partner_id = self.partner_1
        self._clear_cache()
        order.with_user(self.cashier).with_context(generate_pdf=False).action_pos_order_invoice()

        self.assertEqual(order.account_move.amount_residual, 0)
        self.assertRecordValues(self._get_transfer_lines(), [
            {'partner_id': self.public_partner.id, 'balance': 10.6, 'reconciled': True},
            {'partner_id': self.partner_1.id, 'balance': -10.6, 'reconciled': True},
        ])
        self._assert_no_open_receivable()

    def test_payment_processed_from_another_company(self):
        self.open_pos_session()
        order = self._create_order(self.partner_1, to_invoice=True)
        self._pay_online(order, 10.6, company=self.env['res.company'].create({'name': 'Website company'}))

        self.assertEqual(order.account_move.company_id, order.company_id)
        self.assertEqual(order.account_move.amount_residual, 0)

    def test_payment_without_journal_entry(self):
        """ With full accounting, a payment without outstanding account waits for the bank statement. """
        self.provider.journal_id.inbound_payment_method_line_ids.payment_account_id = False
        with patch.object(self.env.registry['account.move'], '_get_invoice_in_payment_state', lambda self: 'in_payment'):
            self.open_pos_session()
            for cash in (0, 5.3):
                order = self._create_order(self.partner_1, to_invoice=True, cash=cash)
                payment = self._pay_online(order, 10.6 - cash)

                self.assertFalse(payment.move_id)
                self.assertEqual(payment.state, 'paid', "The bank statement is not reconciled yet")
                self.assertEqual(order.account_move.matched_payment_ids, payment)
                self.assertEqual(order.account_move.payment_state, 'in_payment')

    def test_closing_with_matched_or_cancelled_payment(self):
        """ The session closes and the orders stay due when their payments were used elsewhere or cancelled. """
        session = self.open_pos_session()
        matched_payment = self._pay_online(self._create_order(self.partner_1), 10.6)
        cancelled_payment = self._pay_online(self._create_order(self.partner_2), 10.6)
        other_invoice = self.init_invoice('out_invoice', partner=self.partner_1, amounts=[10.6], post=True)
        (matched_payment.move_id.line_ids + other_invoice.line_ids).filtered(
            lambda line: line.account_id == matched_payment.destination_account_id,
        ).reconcile()
        cancelled_payment.action_cancel()
        self._close_session_as_cashier(session)

        self.assertRecordValues(self._get_transfer_lines(), [
            {'partner_id': self.partner_2.id, 'balance': 10.6, 'reconciled': False},
            {'partner_id': self.partner_1.id, 'balance': 10.6, 'reconciled': False},
            {'partner_id': self.pos_config.default_partner_id.id, 'balance': -21.2, 'reconciled': True},
        ])

    def test_closing_with_deleted_payment(self):
        """ The session closes and the order stays due when its payment was deleted. """
        session = self.open_pos_session()
        payment = self._pay_online(self._create_order(self.partner_1), 10.6)
        payment.action_draft()
        payment.unlink()
        self._close_session_as_cashier(session)

        self.assertFalse(self._get_transfer_lines())
        self.assertRecordValues(session.sale_move_ids, [{'amount_residual': 10.6}])

    def test_online_method_without_online_payment(self):
        """ Settling a due or making a deposit online is refused, as no money is received. """
        session = self.open_pos_session()
        with self.assertRaisesRegex(UserError, "without an accounting payment"):
            self.online_pm._create_payment_line(
                session, 50, self.partner_1.property_account_receivable_id, "Deposit", self.partner_1,
            )
