# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import time
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

POLLING_INTERVAL = 3  # seconds between two status requests to the provider
CRON_RUN_BUDGET = 60  # seconds a cron run keeps polling before handing over to a new run
STALE_AFTER = 3 * POLLING_INTERVAL  # seconds without a poll before the POS may poll itself
CANCEL_GRACE_PERIOD = 60  # seconds to keep polling a timed-out transaction the terminal refused to cancel
FINAL_STATES = ('success', 'failed', 'cancelled', 'timeout')


class PosTerminalTransaction(models.TransientModel):
    """A payment terminal transaction whose status is polled by the server.

    Terminal modules start tracking a transaction with
    ``pos.payment.method._track_terminal_transaction`` once the terminal accepted it. A cron then
    asks the provider for its status every few seconds and notifies the POS through the bus when
    it changes, until it reaches a final state. Only one cron run polls at a time, and each
    transaction is locked while polled, so the provider is never asked twice for the same status.
    """
    _name = 'pos.terminal.transaction'
    _description = "Point of Sale Terminal Transaction Tracking"
    _order = 'id desc'
    _rec_name = 'transaction_ref'
    # Rows not updated for an hour are deleted by the daily vacuum: a transaction ends within
    # minutes (timeout + grace period) and pending ones are updated at every poll.
    _transient_max_hours = 1.0

    payment_method_id = fields.Many2one('pos.payment.method', required=True, index=True, ondelete='cascade')
    config_id = fields.Many2one('pos.config', ondelete='cascade',
        help="Point of Sale notified when the status changes; all those using the method if empty.")
    transaction_ref = fields.Char(required=True, help="Reference of the transaction at the provider.")
    payment_uuid = fields.Char(help="Uuid of the POS payment line being paid.")
    state = fields.Selection(
        selection=[
            ('pending', "Pending"),
            ('success', "Success"),
            ('failed', "Failed"),
            ('cancelled', "Cancelled"),
            ('timeout', "Timed Out"),
        ],
        required=True, default='pending', index=True,
    )
    message = fields.Char()
    result = fields.Json(help="Provider data of the final status, applied to the payment line by the POS.")
    deadline = fields.Datetime(required=True, help="The transaction is cancelled if still pending after it.")
    last_poll = fields.Datetime()

    _unique_transaction = models.Constraint(
        'unique (payment_method_id, transaction_ref)',
        "A terminal transaction is tracked once per payment method.",
    )

    # -------------------------------------------------------------------------
    # Status
    # -------------------------------------------------------------------------

    def _get_status_payload(self):
        self.ensure_one()
        return {
            'payment_method_id': self.payment_method_id.id,
            'transaction_ref': self.transaction_ref,
            'payment_uuid': self.payment_uuid,
            'state': self.state,
            'message': self.message or '',
            'result': self.result or {},
        }

    def _set_state(self, state, message=None, result=None):
        """Store a new status and notify the POS. Final states are never changed."""
        for transaction in self:
            if transaction.state in FINAL_STATES or (state == transaction.state and not result):
                continue
            transaction.write({'state': state, 'message': message, 'result': result})
            for config in transaction.config_id or transaction.payment_method_id.config_ids:
                config._notify('TERMINAL_TRANSACTION_STATUS', transaction._get_status_payload())

    # -------------------------------------------------------------------------
    # Polling
    # -------------------------------------------------------------------------

    def _lock_pending(self):
        """Lock the pending transactions that nobody else is polling right now."""
        if not self:
            return self
        self.env.cr.execute(SQL(
            "SELECT id FROM %s WHERE id IN %s AND state = 'pending' FOR UPDATE SKIP LOCKED",
            SQL.identifier(self._table), tuple(self.ids),
        ))
        return self.browse(row[0] for row in self.env.cr.fetchall())

    def _poll(self):
        """Ask the provider once for the status of each transaction (locked by the caller)."""
        now = fields.Datetime.now()
        for transaction in self:
            payment_method = transaction.payment_method_id
            try:
                with self.env.cr.savepoint():
                    if transaction.deadline <= now:
                        if payment_method._terminal_cancel_transaction(transaction.transaction_ref):
                            transaction._set_state('timeout')
                            continue
                        if transaction.deadline + timedelta(seconds=CANCEL_GRACE_PERIOD) <= now:
                            transaction._set_state('timeout', self.env._(
                                "No answer from the terminal and it could not be cancelled. Check the terminal."))
                            continue
                        # The terminal refused to cancel (e.g. card inserted): it may still succeed.
                    status = payment_method._terminal_get_transaction_status(transaction.transaction_ref) or {}
                    transaction._set_state(status.get('state', 'pending'), status.get('message'), status.get('result'))
            except Exception:
                _logger.exception("Polling terminal transaction %s failed", transaction.transaction_ref)
            transaction.last_poll = now

    def _poll_pending(self):
        """One polling round over every pending transaction; return how many were polled."""
        transactions = self.search([('state', '=', 'pending')])._lock_pending()
        transactions._poll()
        return len(transactions)

    @api.model
    def _cron_poll_terminal_transactions(self):
        IrCron = self.env['ir.cron']
        run_end = time.monotonic() + CRON_RUN_BUDGET
        while True:
            polled = self._poll_pending()
            remaining = self.search_count([('state', '=', 'pending')])
            time_left = IrCron._commit_progress(polled, remaining=remaining)
            # Stop after a while to free the cron worker: with transactions still pending
            # (`remaining`), the cron framework runs the job again right away.
            if not remaining or time_left < 2 * POLLING_INTERVAL or time.monotonic() + POLLING_INTERVAL > run_end:
                return
            time.sleep(POLLING_INTERVAL)

    @api.model
    def _trigger_polling(self):
        self.env.ref('point_of_sale.ir_cron_poll_terminal_transactions')._trigger()

    def _get_latest_status(self):
        """Status for a POS that may have missed notifications (reconnection, reload).

        If the cron looks stuck, poll the provider here so that the payment still completes.
        """
        stale = fields.Datetime.now() - timedelta(seconds=STALE_AFTER)
        stuck = self.filtered(lambda t: t.state == 'pending' and (t.last_poll or t.create_date) < stale)
        if stuck:
            stuck._lock_pending()._poll()
            self._trigger_polling()
        return [transaction._get_status_payload() for transaction in self]
