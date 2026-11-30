# Part of Odoo. See LICENSE file for full copyright and licensing details.

from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged('post_install', '-at_install')
class TestPosTerminalTransaction(TestPoSCommon):

    def setUp(self):
        super().setUp()
        self.config = self.basic_config
        self.payment_method = self.bank_pm1
        self.PaymentMethod = type(self.payment_method)
        self.Transaction = self.env['pos.terminal.transaction'].sudo()  # as the cron
        self.Transaction.search([]).unlink()  # Only the transactions of the test.
        self.cron = self.env.ref('point_of_sale.ir_cron_poll_terminal_transactions')

    @contextmanager
    def _terminal(self, statuses=(), cancel_ok=True):
        """Fake a terminal that answers `statuses` one after the other, then 'pending'."""
        answers = list(statuses)
        self.status_calls = []
        self.cancel_calls = []

        def get_status(method, ref):
            self.status_calls.append(ref)
            return answers.pop(0) if answers else {'state': 'pending'}

        def cancel(method, ref):
            self.cancel_calls.append(ref)
            return cancel_ok

        with patch.object(self.PaymentMethod, '_is_terminal_backend_polling_enabled', lambda self: True), \
                patch.object(self.PaymentMethod, '_terminal_get_transaction_status', get_status), \
                patch.object(self.PaymentMethod, '_terminal_cancel_transaction', cancel), \
                patch.object(self.env.registry['bus.bus'], '_sendone') as sendone:
            self.sendone = sendone
            yield

    def _notified(self):
        return [call.args[2] for call in self.sendone.call_args_list if call.args[1].endswith('TERMINAL_TRANSACTION_STATUS')]

    def _track(self, ref='TX1'):
        self.assertTrue(self.payment_method._track_terminal_transaction(ref, config_id=self.config.id, payment_uuid='LINE1'))
        return self.Transaction.search([('transaction_ref', '=', ref)])

    def test_not_tracked_without_provider_support(self):
        self.assertFalse(self.payment_method._track_terminal_transaction('TX1'))
        self.assertFalse(self.Transaction.search([]))

    def test_tracked_once_and_cron_triggered(self):
        with self._terminal():
            transaction = self._track()
            self._track()
        self.assertEqual(len(transaction), 1)
        self.assertEqual((transaction.state, transaction.config_id, transaction.payment_uuid), ('pending', self.config, 'LINE1'))
        self.assertTrue(self.env['ir.cron.trigger'].search([('cron_id', '=', self.cron.id)]))

    def test_poll_until_final_state(self):
        result = {'authCode': '123'}
        with self._terminal([{'state': 'pending'}, {'state': 'success', 'message': 'Approved', 'result': result}]):
            transaction = self._track()
            self.assertEqual(self.Transaction._poll_pending(), 1)
            self.assertEqual(transaction.state, 'pending')
            self.assertFalse(self._notified(), "No notification while nothing changes")

            self.Transaction._poll_pending()
            self.assertEqual((transaction.state, transaction.result), ('success', result))
            self.assertEqual(self._notified(), [{
                'payment_method_id': self.payment_method.id,
                'transaction_ref': 'TX1',
                'payment_uuid': 'LINE1',
                'state': 'success',
                'message': 'Approved',
                'result': result,
            }])

            self.assertEqual(self.Transaction._poll_pending(), 0, "Final transactions are not polled")
            self.assertEqual(len(self.status_calls), 2)

    def test_concurrent_transactions(self):
        with self._terminal([{'state': 'failed', 'message': 'Declined'}]):
            first, second = self._track('TX1'), self._track('TX2')
            self.assertEqual(self.Transaction._poll_pending(), 2)
        self.assertEqual(first.state, 'failed')
        self.assertEqual(second.state, 'pending')

    def test_timeout(self):
        with self._terminal():
            transaction = self._track()
            transaction.deadline = fields.Datetime.now() - timedelta(seconds=1)
            self.Transaction._poll_pending()
        self.assertEqual(transaction.state, 'timeout')
        self.assertEqual(self.cancel_calls, ['TX1'])
        self.assertFalse(self.status_calls)

    def test_timeout_when_terminal_refuses_to_cancel(self):
        with self._terminal([{'state': 'pending'}, {'state': 'success'}], cancel_ok=False):
            transaction = self._track()
            transaction.deadline = fields.Datetime.now() - timedelta(seconds=1)
            self.Transaction._poll_pending()
            self.assertEqual(transaction.state, 'pending', "Keeps polling: the payment may still go through")
            self.Transaction._poll_pending()
            self.assertEqual(transaction.state, 'success')

            other = self._track('TX2')
            other.deadline = fields.Datetime.now() - timedelta(hours=1)
            self.Transaction._poll_pending()
            self.assertEqual(other.state, 'timeout')

    def test_provider_error_keeps_polling(self):
        with self._terminal():
            transaction = self._track()
            with patch.object(self.PaymentMethod, '_terminal_get_transaction_status', side_effect=ValueError('boom')), \
                    self.assertLogs('odoo.addons.point_of_sale.models.pos_terminal_transaction', 'ERROR'):
                self.Transaction._poll_pending()
        self.assertEqual(transaction.state, 'pending')
        self.assertTrue(transaction.last_poll)

    def test_status_for_reconnecting_pos(self):
        with self._terminal([{'state': 'cancelled'}]):
            transaction = self._track()
            self.assertEqual(self.payment_method.get_terminal_transaction_status(['TX1', 'UNKNOWN'])[0]['state'], 'pending')
            self.assertFalse(self.status_calls, "The cron polls; the POS call only reads")

            # The cron looks stuck: the POS call polls the provider itself.
            transaction.last_poll = fields.Datetime.now() - timedelta(minutes=1)
            statuses = self.payment_method.get_terminal_transaction_status(['TX1'])
        self.assertEqual([s['state'] for s in statuses], ['cancelled'])
        self.assertEqual(self.payment_method.get_terminal_transaction_status(['UNKNOWN']), [])

    def test_update_from_terminal_module(self):
        with self._terminal():
            transaction = self._track()
            self.payment_method._update_terminal_transaction('TX1', 'cancelled')
            self.payment_method._update_terminal_transaction('TX1', 'success')
        self.assertEqual(transaction.state, 'cancelled', "A final state never changes")
        self.assertEqual(len(self._notified()), 1)
