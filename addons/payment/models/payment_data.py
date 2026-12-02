# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import traceback

from odoo import api, fields, models
from odoo.exceptions import LockError
from odoo.fields import Domain
from odoo.tools.sql import create_index, make_index_name

_logger = logging.getLogger(__name__)


class PaymentData(models.Model):
    _name = "payment.data"
    _description = "Pending payment data payload to process"

    def _auto_init(self):
        """Create a partial index to speed up the search of non-errored records."""
        super()._auto_init()
        create_index(
            self.env.cr,
            make_index_name(self._table, "errored"),
            self._table,
            ["id"],
            where="errored IS NOT TRUE",
        )

    transaction_id = fields.Many2one(
        string="Transaction",
        comodel_name="payment.transaction",
        ondelete="restrict",
        required=True,
        index=True,
    )
    payload = fields.Json(string="Payload", required=True)
    errored = fields.Boolean(string="Failed")
    error_traceback = fields.Text(string="Error Traceback")

    @api.model
    def _cron_process(self):
        """Run the processing of pending payment data.

        Payment data records are processed in insertion order to ensure that older transactions are
        handled first and that same-transaction operations are applied in the correct sequence.

        After successful processing, payment data records are deleted and the transactions are
        post-processed. If the processing fails, the records are marked as errored and left for
        manual intervention. If the post-processing fails, it is rolled back without affecting the
        processing and deferred to the post-processing cron.

        :rtype: None
        """
        api.process.run_cron(self, "_process_payload", search_order="id", search_limit=1000)

    _process_payload_cron_id = "payment.processing_cron"
    _process_payload_precondition = Domain("errored", "=", False)

    def _process_payload(self):
        """Process the payment data and post-process the transaction.

        :raise LockError: If the relevant transactions could not be locked.
        :rtype: None
        """
        self.ensure_one()
        # Lock relevant records to prevent concurrent handling and to restrict prefetching
        tx = self.transaction_id
        txs_to_lock = tx | tx.source_transaction_id  # Processing might update the source tx
        if txs_to_lock.try_lock_for_update() != txs_to_lock:  # Not all locks were acquired
            raise LockError(self.env._("Cannot lock the transaction %s.", tx.reference))

        # Process the payment data
        tx.with_context(
            # Relevant records have been locked above; no concurrent write is possible
            payment_safe_write=True
        )._process(self.payload)
        self.unlink()

        # Post-process the tx and its source tx, whose state may have changed during processing.
        # Post-processing must not roll back the processing: on failure, it is rolled back to a
        # savepoint and deferred to the post-processing cron. The client is notified either way.
        tx._try_post_process()

    def _process_payload_error_handler(self, exception):
        if isinstance(exception, LockError):
            # Skip for now; will be retried on the next run
            self.env.ref("payment.processing_cron")._trigger()
            return
        self.write({
            "errored": True,
            "error_traceback": "".join(traceback.format_exception(exception)),
        })
        _logger.error(
            "Failed to process payment data %s for transaction %s.",
            self.id,
            self.transaction_id.reference,
            exc_info=exception,
        )
