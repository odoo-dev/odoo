# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

import requests
from requests.exceptions import HTTPError, RequestException

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DPOPAY_DEFAULT_TIMEOUT = 60


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    dpopay_client_id = fields.Char(string='DPO Pay Client ID', help="The Client ID provided by DPO Pay for authenticating requests.")
    dpopay_client_secret = fields.Char(string='DPO Pay Client Secret', help="The Client Secret provided by DPO Pay for secure access. Keep it confidential.", groups="point_of_sale.group_pos_manager")
    dpopay_mid = fields.Char(string='DPO Pay Merchant ID', help="Enter the Merchant ID assigned by DPO Pay (e.g., 123456789012).")
    dpopay_tid = fields.Char(string='DPO Pay Terminal ID', help="Enter the unique Terminal ID (TID) of your DPO Pay POS terminal (e.g., XXXXXXXX).")
    dpopay_payment_mode = fields.Selection(
        selection=[('card', 'Card'), ('momo', 'Mobile Money')],
        default='card',
        help="Choose allowed payment mode:\nCard - regular card payments\nMobile Money - M-Pesa / Airtel Mobile Money",
    )
    dpopay_chain_id = fields.Char(string='DPO Pay Chain-ID', help="Enter the Chain-ID header value(e.g., DPO-DTM-Testing)")
    dpopay_test_mode = fields.Boolean(string='Enable Test Mode', help="Check this to use DPO Pay's sandbox environment for testing purposes.")
    dpopay_bearer_token = fields.Char(default='Token', help="Bearer token used for authenticating requests. Automatically refreshed when expired.", groups="point_of_sale.group_pos_manager")

    def _get_terminal_provider_selection(self):
        return super()._get_terminal_provider_selection() + [('dpopay', 'DPO Pay')]

    def _get_dpopay_transaction_type(self):
        if self.dpopay_payment_mode == 'momo':
            return 'pushPaymentDpoMomoSale'
        return 'pushPaymentSale'

    def send_dpopay_request(self, data, endpoint):
        self.ensure_one()
        # Only meant for Odoo, DPO Pay must not receive them.
        order_uuid = data.pop('orderUuid', None)
        cancel_reason = data.pop('cancelReason', None)
        payment_uuid = data.pop('paymentUuid', None)
        config_id = data.pop('configId', None)
        if endpoint == 'start-transaction':
            data['transactionType'] = self._get_dpopay_transaction_type()
        response = self._execute_dpopay_api_request(data, endpoint)
        self._dpopay_log_transaction(data, endpoint, response, order_uuid=order_uuid, cancel_reason=cancel_reason)

        source_id = data.get('sourceId')
        if endpoint == 'start-transaction' and payment_uuid and not response.get('errorMessage'):
            # Only POS versions that send the payment uuid wait for the bus; older ones keep polling.
            response['backendPolling'] = self._track_terminal_transaction(
                source_id, config_id=config_id, payment_uuid=payment_uuid)
        elif endpoint == 'cancel-transaction' and response.get('responseCode'):
            self._update_terminal_transaction(source_id, 'timeout' if cancel_reason == 'timeout' else 'cancelled')
        return response

    # Server-side polling (see point_of_sale's pos.payment.method)

    def _is_terminal_backend_polling_enabled(self):
        return self.payment_provider == 'dpopay' or super()._is_terminal_backend_polling_enabled()

    def _terminal_get_transaction_status(self, transaction_ref):
        if self.payment_provider != 'dpopay':
            return super()._terminal_get_transaction_status(transaction_ref)
        status = self.send_dpopay_request({'sourceId': transaction_ref}, 'get-status')
        error = status.get('errorMessage')
        description = status.get('resultCodeDescription') or status.get('displayText')
        if error == 'Transaction not found':
            return {'state': 'failed', 'message': _("The terminal has no transaction with this reference.")}
        if error:
            # Network or API error: try again at the next poll, the deadline bounds the retries.
            return {'state': 'pending', 'message': error}
        if status.get('declined') or (status.get('complete') and not status.get('success')):
            return {'state': 'failed', 'message': description or _("Payment is unsuccessful.")}
        if status.get('offline'):
            return {'state': 'failed', 'message': _("DPO Pay terminal is currently offline.")}
        if not status.get('complete'):
            return {'state': 'pending'}
        result = self.send_dpopay_request({'sourceId': transaction_ref}, 'get-result')
        if not result.get('success') or result.get('errorMessage'):
            return {'state': 'pending', 'message': result.get('errorMessage')}
        return {'state': 'success', 'message': description, 'result': result}

    def _terminal_cancel_transaction(self, transaction_ref):
        if self.payment_provider != 'dpopay':
            return super()._terminal_cancel_transaction(transaction_ref)
        response = self.send_dpopay_request({'sourceId': transaction_ref, 'cancelReason': 'timeout'}, 'cancel-transaction')
        return bool(response.get('responseCode'))

    def _dpopay_log_transaction(self, data, endpoint, response, order_uuid=None, cancel_reason=None):
        source_id = data.get('sourceId')
        if not source_id:
            return  # Terminal readiness check, not a transaction.
        response = response if isinstance(response, dict) else {}
        error = response.get('errorMessage')
        description = response.get('resultCodeDescription') or response.get('displayText')

        if endpoint == 'start-transaction':
            currency = self.journal_id.currency_id or self.company_id.currency_id
            try:
                amount = int(data.get('amount')) / 10 ** currency.decimal_places
            except (TypeError, ValueError):
                amount = None
            state = 'failed' if error else 'processing'
            self._log_terminal_transaction(source_id, state, amount=amount, message=error, order_uuid=order_uuid)
        elif endpoint == 'get-status':
            if error == 'Transaction not found':
                self._log_terminal_transaction(source_id, 'failed', message=_("Unknown to the terminal"))
            elif error:
                return
            elif response.get('declined') or (response.get('complete') and not response.get('success')):
                self._log_terminal_transaction(source_id, 'failed', message=description)
            elif response.get('offline'):
                self._log_terminal_transaction(source_id, 'failed', message=_("Terminal offline"))
            elif not response.get('complete'):
                self._log_terminal_transaction(source_id, 'processing')
            # Approved: get-result logs the success.
        elif endpoint == 'get-result' and response.get('success') and not error:
            self._log_terminal_transaction(source_id, 'success', message=description)
        elif endpoint == 'cancel-transaction' and response.get('responseCode'):
            self._log_terminal_transaction(source_id, 'timeout' if cancel_reason == 'timeout' else 'cancelled')

    def _get_dpopay_base_url(self, is_token=False):
        self.ensure_one()
        host = (self.dpopay_test_mode and 'api-dev.network.global') or 'api.network.global'

        if is_token:
            return f'https://{host}/v1'
        return f'https://{host}/ngenius-webapi/payments/push/v1/tid:{self.dpopay_tid}/mid:{self.dpopay_mid}'

    def _dpopay_headers(self, token_expired=False):
        self.ensure_one()
        token = self._generate_dpopay_token() if token_expired else self.sudo().dpopay_bearer_token
        return {
            'Authorization': f'Bearer {token}',
            'Chain-ID': self.dpopay_chain_id,
        }

    def _generate_dpopay_token(self):
        self.ensure_one()
        auth = requests.auth.HTTPBasicAuth(self.dpopay_client_id, self.sudo().dpopay_client_secret)
        url = f'{self._get_dpopay_base_url(is_token=True)}/tokenkc/generate'

        _logger.info('Sending request to %s to generate new token', url)
        response = requests.get(url, auth=auth, timeout=DPOPAY_DEFAULT_TIMEOUT)
        response_json = response.json()
        response.raise_for_status()
        access_token = response_json.get('access_token')

        if not access_token:
            raise UserError(_('Unable to retrieve DPO Pay bearer token: check Client ID and Client Secret.'))

        # The token is short-lived and refreshed automatically to keep the payment flow working.
        # sudo() is used because POS users only have read access to this model.
        self.sudo().write({'dpopay_bearer_token': access_token})
        return access_token

    def _execute_dpopay_api_request(self, payload, endpoint):
        self.ensure_one()
        if endpoint not in ('start-transaction', 'get-result', 'get-status', 'cancel-transaction'):
            raise UserError(_('Invalid endpoint'))

        mode = 'Test' if self.dpopay_test_mode else 'Production'
        url = f'{self._get_dpopay_base_url()}/{endpoint}'
        try:
            def _send_request(token_expired=False):
                headers = self._dpopay_headers(token_expired)
                _logger.info('Sending request to %s | Mode: %s | Headers: %s | Source ID: %s | Transaction Type: %s', url, mode, list(headers.keys()), payload.get('sourceId'), payload.get('transactionType'))
                response = requests.post(url, json=payload, headers=headers, timeout=DPOPAY_DEFAULT_TIMEOUT)
                response_json = response.json()
                return response, response_json

            response, response_json = _send_request()
            errorCode = response_json.get('error_code') or response_json.get('resultCode')
            # Refresh Token and Retry the request if the token is expired (999912) or invalid (999913)
            if response.status_code == 401 and errorCode in ('999912', '999913'):
                _logger.info('Token expired or invalid — regenerating token...')
                response, response_json = _send_request(token_expired=True)

            response.raise_for_status()
            return response_json

        except HTTPError as error:
            _logger.warning('HTTPError: %s | Mode: %s | Source ID: %s | Transaction Type: %s', error, mode, payload.get('sourceId'), payload.get('transactionType'))
            error_json = error.response.json()
            error_code = str(error_json.get('error_code') or error_json.get('errorCode') or error_json.get('resultCode'))
            error_message = error_json.get('errorMessage') or error_json.get('error_description') or error_json.get('resultDescription') or str(error_json)

            if error_code == '403' and error_message == 'Terminal not ready':
                error_message = _("%s. Please ensure the device is online and confirm that the Merchant ID (MID) and Terminal ID (TID) are correct.", error_message)

            if error_code == '999911':
                error_message = _("Invalid Chain ID. Please verify the configuration. %s", error_message)

            return {'errorMessage': error_message}

        except RequestException as error:
            _logger.warning('%s: %s | Mode: %s | Source ID: %s', error.__class__.__name__, error, mode, payload.get('sourceId'))
            return {'errorMessage': str(error)}
