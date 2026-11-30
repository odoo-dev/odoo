# Part of Odoo. See LICENSE file for full copyright and licensing details.

from contextlib import contextmanager
from unittest.mock import Mock, patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

REQUESTS_POST = 'odoo.addons.pos_dpopay.models.pos_payment_method.requests.post'


@tagged('post_install', '-at_install')
class TestPosDpoPayBackendPolling(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payment_method = cls.env['pos.payment.method'].create({
            'name': 'DPO Pay',
            'type': 'bank',
            'payment_provider': 'dpopay',
            'dpopay_mid': '123456789012',
            'dpopay_tid': 'TESTTID',
            'dpopay_chain_id': 'CHAIN',
        })
        cls.Transaction = cls.env['pos.terminal.transaction']

    @contextmanager
    def _terminal(self, responses):
        """Answer each DPO Pay endpoint with ``responses[endpoint]`` and record what was sent."""
        self.sent = []

        def post(url, json=None, **kwargs):
            endpoint = url.rsplit('/', 1)[-1]
            self.sent.append((endpoint, dict(json)))
            response = Mock(status_code=200)
            response.json.return_value = responses[endpoint]
            return response

        with patch(REQUESTS_POST, post):
            yield

    def _start(self, **data):
        return self.payment_method.send_dpopay_request({'sourceId': 'SRC1', 'amount': '100', **data}, 'start-transaction')

    def test_start_tracks_transaction(self):
        with self._terminal({'start-transaction': {'success': True}}):
            response = self._start(paymentUuid='LINE1', configId=0)
        self.assertTrue(response['backendPolling'])
        self.assertNotIn('paymentUuid', self.sent[0][1], "Odoo-only keys must not reach DPO Pay")
        self.assertNotIn('configId', self.sent[0][1])
        transaction = self.Transaction.search([('transaction_ref', '=', 'SRC1')])
        self.assertEqual((transaction.state, transaction.payment_uuid), ('pending', 'LINE1'))

    def test_old_pos_keeps_polling(self):
        with self._terminal({'start-transaction': {'success': True}}):
            response = self._start()
        self.assertNotIn('backendPolling', response)
        self.assertFalse(self.Transaction.search([('transaction_ref', '=', 'SRC1')]))

    def test_failed_start_is_not_tracked(self):
        with patch.object(type(self.payment_method), '_execute_dpopay_api_request', return_value={'errorMessage': 'Terminal not ready'}):
            response = self._start(paymentUuid='LINE1')
        self.assertNotIn('backendPolling', response)
        self.assertFalse(self.Transaction.search([('transaction_ref', '=', 'SRC1')]))

    def test_status_mapping(self):
        approved = {'success': True, 'complete': True, 'resultCode': '00', 'resultCodeDescription': '00 - Approved'}
        result = {**approved, 'authCode': '333777', 'panMasked': '4069 04** **** 2831'}
        cases = [
            ({'get-status': {'success': True, 'complete': False, 'inProgress': True}}, 'pending'),
            ({'get-status': {'success': False, 'complete': True, 'declined': True}}, 'failed'),
            ({'get-status': {'success': True, 'complete': False, 'offline': True}}, 'failed'),
            ({'get-status': approved, 'get-result': {'success': False}}, 'pending'),
            ({'get-status': approved, 'get-result': result}, 'success'),
        ]
        for responses, state in cases:
            with self.subTest(state=state), self._terminal(responses):
                status = self.payment_method._terminal_get_transaction_status('SRC1')
                self.assertEqual(status['state'], state)
        self.assertEqual(status['result'], result)
        self.assertEqual([endpoint for endpoint, _data in self.sent], ['get-status', 'get-result'])

        with patch.object(type(self.payment_method), '_execute_dpopay_api_request',
                          return_value={'errorMessage': 'Transaction not found'}):
            self.assertEqual(self.payment_method._terminal_get_transaction_status('SRC1')['state'], 'failed')

    def test_cancel(self):
        with self._terminal({'start-transaction': {'success': True}, 'cancel-transaction': {'responseCode': '00'}}):
            self._start(paymentUuid='LINE1')
            self.payment_method.send_dpopay_request({'sourceId': 'SRC1'}, 'cancel-transaction')
        self.assertEqual(self.Transaction.search([('transaction_ref', '=', 'SRC1')]).state, 'cancelled')

    def test_timeout_cancels_on_terminal(self):
        with self._terminal({'cancel-transaction': {'responseCode': '00'}}):
            self.assertTrue(self.payment_method._terminal_cancel_transaction('SRC1'))
        self.assertEqual(self.sent, [('cancel-transaction', {'sourceId': 'SRC1'})])
        with self._terminal({'cancel-transaction': {'errorMessage': 'Cannot cancel'}}):
            self.assertFalse(self.payment_method._terminal_cancel_transaction('SRC1'))
