from __future__ import annotations

import logging
import traceback
import typing
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

if typing.TYPE_CHECKING:
    from collections.abc import Collection

_logger = logging.getLogger(__name__)

DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_RETRY_DELAY = 60  # seconds
MAX_RETRY_DELAY = timedelta(days=1)


class IrJobError(models.Model):
    """Failures of processes (see :mod:`odoo.orm.process_jobs`).

    There is one row per record and process. It implements the backoff of
    the failing records and the dead letter queue. When the record is
    processed successfully, the error is kept in the state ``ok``; only
    :meth:`_record_success` sets that state.
    """
    _name = 'ir.job.error'
    _description = "Job Error"
    _order = 'last_failure DESC, id DESC'

    res_model = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Many2oneReference(string="Record ID", model_field='res_model', required=True, readonly=True)
    process_name = fields.Char(string="Process", required=True, readonly=True)

    attempt_count = fields.Integer(string="Attempts", default=1, readonly=True)
    error_type = fields.Char(readonly=True)
    traceback = fields.Text(readonly=True)
    first_failure = fields.Datetime(default=fields.Datetime.now, readonly=True)
    last_failure = fields.Datetime(default=fields.Datetime.now, readonly=True)
    next_attempt_at = fields.Datetime(string="Next Attempt", readonly=True)
    state = fields.Selection(
        [('retry', "Retry"), ('dead', "Dead"), ('ok', "Solved")],
        default='retry', required=True, readonly=True,
    )

    _record_uniq = models.UniqueIndex('(res_model, process_name, res_id)')
    _next_attempts_idx = models.Index('(res_model, process_name, next_attempt_at DESC)')
    _check_next_attempt_retry = models.Constraint(
        "CHECK(state <> 'retry' OR next_attempt_at IS NOT NULL)",
        "Only the errors to retry have a next attempt.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('state') == 'ok' for vals in vals_list):
            raise UserError(self.env._("Errors are solved only by processing the records."))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('state') == 'dead':
            vals['next_attempt_at'] = None
        return super().write(vals)

    @api.depends('res_model', 'res_id', 'process_name')
    def _compute_display_name(self):
        for error in self:
            error.display_name = f"{error.res_model},{error.res_id}: {error.process_name}"

    # ------------------------------------------------------------
    # process API (see odoo.orm.process_jobs)

    @api.model
    def _has_failures(self, res_model: str, process_name: str) -> bool:
        """Return whether the process has errors which are not ok."""
        return bool(self.env.execute_query(SQL(
            """SELECT 1 FROM ir_job_error
            WHERE res_model = %s AND process_name = %s AND state != 'ok'
            LIMIT 1""",
            res_model, process_name,
        )))

    @api.model
    def _backoff_sql(self, res_model: str, process_name: str, id_column: SQL) -> SQL:
        """SQL condition to exclude the records in backoff or dead."""
        return SQL(
            """NOT EXISTS (
                SELECT 1 FROM ir_job_error e
                WHERE e.res_model = %s AND e.process_name = %s AND e.res_id = %s
                AND e.next_attempt_at > %s
            )""",
            res_model, process_name, id_column, self.env.cr.now(),
        )

    @api.model
    def _get_max_attempts(self, res_model: str, process_name: str) -> int:
        """Return the number of failures before an error is dead, 0 for unlimited."""
        return getattr(self.env[res_model], process_name + '_max_attempts', DEFAULT_MAX_ATTEMPTS) or 0

    @api.model
    def _get_retry_delay(self, process_name: str, record: models.BaseModel, error: IrJobError) -> timedelta:
        """Return the delay before retrying the record."""
        retry_delay = getattr(type(record), process_name + '_retry_delay', DEFAULT_RETRY_DELAY)
        if callable(retry_delay):
            return retry_delay(record, error)
        if not isinstance(retry_delay, (int, float)):
            raise TypeError(f"{record._name}.{process_name}_retry_delay is not a number or a function")
        delay = timedelta(seconds=retry_delay * 2 ** (error.attempt_count - 1))
        return min(delay, MAX_RETRY_DELAY)

    @api.model
    def _record_failure(self, res_model: str, process_name: str, res_ids: Collection[int], exception: Exception) -> None:
        """Record the failure of processing the records."""
        if not res_ids:
            return
        now = self.env.cr.now()
        error_type = f"{type(exception).__module__}.{type(exception).__qualname__}"
        tb = ''.join(traceback.format_exception(exception))
        max_attempts = self._get_max_attempts(res_model, process_name)
        errors = self.search([
            ('res_model', '=', res_model),
            ('process_name', '=', process_name),
            ('res_id', 'in', list(res_ids)),
        ])
        error_by_res_id = {error.res_id: error for error in errors}
        for record in self.env[res_model].browse(res_ids):
            vals = {'error_type': error_type, 'traceback': tb, 'last_failure': now}
            if error := error_by_res_id.get(record.id):
                if error.state == 'ok':
                    vals['first_failure'] = now  # new series of failures
                vals['attempt_count'] = error.attempt_count + 1
                error.write(vals)
            else:
                error = self.create({
                    **vals,
                    'res_model': res_model,
                    'res_id': record.id,
                    'process_name': process_name,
                    'first_failure': now,
                })
            if max_attempts and error.attempt_count >= max_attempts:
                error.write({'state': 'dead', 'next_attempt_at': False})
                _logger.warning("process:%s:%s: dead after %d attempts: %s", res_model, process_name, error.attempt_count, record)
            else:
                error.write({'state': 'retry', 'next_attempt_at': now + self._get_retry_delay(process_name, record, error)})
        self.flush_model()

    @api.model
    def _record_success(self, res_model: str, process_name: str, res_ids: Collection[int]) -> None:
        """Mark the errors of the records as ok, after a successful run."""
        if not res_ids:
            return
        self.invalidate_model()
        self.env.execute_query(SQL(
            """UPDATE ir_job_error
            SET state = 'ok', next_attempt_at = NULL, write_date = %s, write_uid = %s
            WHERE res_model = %s AND process_name = %s AND res_id IN %s AND state != 'ok'""",
            self.env.cr.now(), self.env.uid, res_model, process_name, tuple(res_ids),
        ))

    # ------------------------------------------------------------
    # actions

    def action_retry(self):
        """Retry the records now, by triggering their processing."""
        errors = self.filtered(lambda e: e.state != 'ok')
        errors.write({'state': 'retry', 'next_attempt_at': self.env.cr.now()})
        for (res_model, process_name), errors in errors.grouped(lambda e: (e.res_model, e.process_name)).items():
            if res_model not in self.env:
                errors.update({
                    'state': 'dead',
                    'error_type': 'invalid model',
                })
                continue
            records = self.env[res_model].browse(errors.mapped('res_id'))
            if missing := (records - records.exists()):
                missing_errors = errors.filtered(lambda e: e.res_id in missing._ids)
                missing_errors.update({
                    'state': 'dead',
                    'error_type': 'record does not exist',
                })
                records -= missing
            if records:
                api.process.later(records, process_name)

    @api.autovacuum
    def _gc_job_errors(self, max_age=timedelta(weeks=1)):
        """Delete the errors which are ok or dead since ``max_age``."""
        self.env.execute_query(SQL(
            """DELETE FROM ir_job_error
            WHERE state IN ('ok', 'dead') AND write_date < %s""",
            self.env.cr.now() - max_age,
        ))
        _logger.info("Deleted %d old job errors", self.env.cr.rowcount)
