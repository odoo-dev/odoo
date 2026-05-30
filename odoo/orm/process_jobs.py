"""State-based processing of records.

A *process* is a method of a model which processes records matching a
precondition, and moves them out of it (for instance by changing their state).
The "queue" of a process is thus the set of records matching the precondition.
The process is declared by conventions, for a method ``_<p>``:

- ``_<p>_precondition``: domain of the records to process (required);
- ``_<p>_cron_id``: xmlid or id of the cron job processing the queue (required);
- ``_<p>_error_handler(records, exception)``: called when a batch fails
  (required), see below;
- ``_<p>_batch_size``: number of records per call (default: 1);
- ``_<p>_order``: order string or ``function(records) -> records`` to sort
  the records of a batch;
- ``_<p>_allow_referencing``: lock mode (default: True);
- ``_<p>_max_attempts``: number of failures before an error becomes dead
  (default: 5, 0 for unlimited);
- ``_<p>_retry_delay``: base delay in seconds for the exponential backoff, or
  ``method(record, error) -> timedelta`` (default: 60).

The attempts and the retry delay are read by ``ir.job.error``.
The precondition and batch size may also be methods of the model, called
without arguments, so that sub-modules can override them with ``super()``.

The error handler is called after the rollback of the batch:

- returning ``None`` continues with the next batch;
- returning :data:`RetrySplit` retries every record of the batch alone;
- returning :data:`StopProcessing` stops the run cleanly;
- raising an exception stops the run and propagates the exception.

The changes made by the handler are kept, except when it raises.

Records still matching the precondition after a failure are recorded in
``ir.job.error``, which implements the backoff and the dead letter queue.

The drivers are the functions in :class:`process`: ``run_try_now``,
``after_request``, ``later`` and ``run_cron``. They run as the user of the
cron job; ``run_try_now`` and ``after_request`` with an empty context.
"""
from __future__ import annotations

import contextlib
import enum
import logging
import time
import typing
from contextvars import ContextVar
from datetime import datetime, timedelta

from odoo.tools import SQL, OrderedSet, split_every
from odoo.tools.misc import SENTINEL

from .domains import Domain
from .environments import Environment
from .models import BaseModel
from .registry import Registry
from .utils import SUPERUSER_ID

if typing.TYPE_CHECKING:
    from collections.abc import Callable

_logger = logging.getLogger(__name__)


class ErrorAction(enum.Enum):
    """Values returned by an error handler to control the run."""
    RetrySplit = 'retry_split'
    """Retry each record of the batch alone; for a single record, the
    exception is propagated."""
    StopProcessing = 'stop'
    """Stop the processing run cleanly."""


class ProcessingState[M: BaseModel]:
    """The specification of a process and the state of a run."""

    def __init__(self, model: M, process_name: str):
        if not isinstance(model, BaseModel):
            raise TypeError(f"Expecting a model, got {model!r}")
        if not process_name or '__' in process_name:
            raise ValueError(f"Invalid process name {process_name!r}")
        self.model_name = model._name
        self.process_name = process_name

        Model = type(model)
        model = model.sudo()
        process = getattr(Model, process_name, None)
        if not callable(process):
            raise TypeError(f"{self.identifier}: method not found")
        self.process: Callable[[M], typing.Any] = process
        error_handler = getattr(Model, process_name + '_error_handler', None)
        if not callable(error_handler):
            raise TypeError(f"{self.identifier}: missing {process_name}_error_handler")
        self.error_handler: Callable[[M, Exception], ErrorAction | None] = error_handler

        precondition = getattr(model, process_name + '_precondition', None)
        if callable(precondition):
            precondition = precondition()
        if precondition is None:
            raise TypeError(f"{self.identifier}: missing {process_name}_precondition")
        precondition = Domain(precondition).optimize(model)
        if precondition.is_true():
            raise ValueError(f"{self.identifier}: the precondition must not be always true")
        self.precondition = precondition

        cron_id = getattr(model, process_name + '_cron_id', None)
        if not isinstance(cron_id, (str, int)) or not cron_id:
            raise TypeError(f"{self.identifier}: missing {process_name}_cron_id")
        self.cron_id: str | int = cron_id

        batch_size = getattr(model, process_name + '_batch_size', 1)
        if callable(batch_size):
            batch_size = batch_size()
        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError(f"{self.identifier}: invalid batch size {batch_size!r}")
        self.batch_size: int = batch_size

        self.allow_referencing = bool(getattr(model, process_name + '_allow_referencing', True))

        sorter = getattr(Model, process_name + '_order', None)
        if sorter is None:
            sorter = lambda records: records  # ruff:ignore[lambda-assignment]
        elif isinstance(sorter, str):
            order_spec = sorter
            sorter = lambda records: records.sorted(order_spec)  # ruff:ignore[lambda-assignment]
        elif not callable(sorter):
            raise TypeError(f"{self.identifier}: {process_name}_order is not a string or a function")
        self.record_sorter: Callable[[M], M] = sorter

        # run state
        self.end_time: float | None = None
        self._has_errors: bool | None = None
        self.skip_ids: set[int] = set()  # processed, but still queued
        self._resource_key = None
        self._resource_value = None
        self._resource_exit: Callable | None = None

    @property
    def identifier(self) -> str:
        return f"process:{self.model_name}:{self.process_name}"

    def __repr__(self):
        return f"<ProcessingState {self.identifier}>"

    def matches(self, model: BaseModel, process_name: str) -> bool:
        return isinstance(model, BaseModel) and model._name == self.model_name and process_name == self.process_name

    # ------------------------------------------------------------
    # resources

    def get_resource(self, key):
        """Get the resource if it was set for the key, else None."""
        if self._resource_exit is not None and self._resource_key == key:
            return self._resource_value
        return None

    def set_resource(self, resource, key):
        """Release the current resource and set the new one (if not None)."""
        self.release_resource()
        if resource is None:
            return None
        if hasattr(resource, '__enter__'):
            self._resource_value = resource.__enter__()  # ruff:ignore[unnecessary-dunder-call]
            self._resource_exit = resource.__exit__
        else:
            self._resource_value = resource
            self._resource_exit = lambda *exc_info: None
        self._resource_key = key
        return self._resource_value

    def release_resource(self, exc_type=None, exc=None, tb=None) -> None:
        resource_exit = self._resource_exit
        self._resource_key = self._resource_value = self._resource_exit = None
        if resource_exit is not None:
            resource_exit(exc_type, exc, tb)

    # ------------------------------------------------------------
    # helpers

    def get_cron(self, model: BaseModel) -> BaseModel:
        if progress_id := model.env.context.get('ir_cron_progress_id'):
            # more precise cron, the original cron job could be copied
            if cron := model.env['ir.cron.progress'].sudo().browse(progress_id).cron_id:
                return cron
        cron_id = self.cron_id
        if isinstance(cron_id, str):
            cron = model.env.ref(cron_id)
            assert cron._name == 'ir.cron', f"{cron_id} is not an ir.cron"
        else:
            cron = model.env['ir.cron'].browse(cron_id).ensure_one()
        return cron.sudo()

    def _lock(self, records: M) -> M:
        records = records.try_lock_for_update(allow_referencing=self.allow_referencing)
        records.invalidate_recordset()  # read the values after the lock
        return records.filtered_domain(self.precondition)

    def _commit(self, env: Environment, processed: int = 0, remaining: int | None = None) -> float:
        """Commit and return the remaining time."""
        if env.context.get('ir_cron_progress_id'):
            return env['ir.cron']._commit_progress(processed, remaining=remaining)
        env.cr.commit()
        if env.registry is not env['ir.cron'].pool:
            return 0  # registry changed, no time left
        if self.end_time is None:
            return float('inf')
        return max(self.end_time - time.monotonic(), 0)

    # ------------------------------------------------------------
    # errors (see ir.job.error)

    def has_errors(self, env: Environment) -> bool:
        if self._has_errors is None:
            self._has_errors = env['ir.job.error'].sudo()._has_failures(self.model_name, self.process_name)
        return self._has_errors

    def record_errors(self, records: M, exception: Exception) -> None:
        """Record the failure of the records which are still queued."""
        if records := records.filtered_domain(self.precondition):
            self._has_errors = True
            records.env['ir.job.error'].sudo()._record_failure(self.model_name, self.process_name, records._ids, exception)

    def mark_ok(self, records: M) -> None:
        if records and self.has_errors(records.env):
            records.env['ir.job.error'].sudo()._record_success(self.model_name, self.process_name, records._ids)

    # ------------------------------------------------------------
    # processing with commits

    def run_records_with_commit(self, records: M) -> float:
        """Process the queued records, committing after each batch.

        Return the remaining time.
        """
        remaining_time = None
        records = self.record_sorter(records.filtered_domain(self.precondition))
        for batch in split_every(self.batch_size, records._ids, records.browse):
            batch = self._lock(batch)
            if not batch:
                continue
            remaining_time = self.run_batch_with_commit(batch)
            if not remaining_time:
                break
        if remaining_time is None:
            remaining_time = self._commit(records.env)
        return remaining_time

    def run_batch_with_commit(self, batch: M) -> float:
        """Process a locked batch where precondition is met and commit.

        Return the remaining time, 0 to stop.
        """
        try:
            self.process(batch)
            self.mark_ok(batch)
            remaining_time = self._commit(batch.env, len(batch))
        except Exception as exception:  # noqa: BLE001
            batch.env.cr.rollback()
            return self._handle_error_with_commit(batch, exception)
        self.skip_unchanged(batch)
        return remaining_time

    def _handle_error_with_commit(self, batch: M, exception: Exception) -> float:
        env = batch.env
        try:
            action = self.error_handler(batch, exception)
        except Exception:
            env.cr.rollback()
            self.record_errors(batch, exception)
            self._commit(env)
            raise
        if action is ErrorAction.RetrySplit:
            if len(batch) < 2:
                raise exception
            remaining_time = self._commit(env)
            for record in batch:
                if not remaining_time:
                    break
                if not (record := self._lock(record)):
                    continue
                remaining_time = self.run_batch_with_commit(record)
            return remaining_time
        self.record_errors(batch, exception)
        remaining_time = self._commit(env)
        if action is ErrorAction.StopProcessing:
            remaining_time = 0
        return remaining_time

    # ------------------------------------------------------------
    # processing in the current transaction

    def run_records_in_transaction(self, records: M, savepoint: bool = True) -> M:
        """Process the queued records in the current transaction.

        Return the processed records.
        """
        processed = []
        records = self.record_sorter(self._lock(records))
        for batch in split_every(self.batch_size, records._ids, records.browse):
            done, stop = self.run_batch_in_transaction(batch, savepoint)
            processed.extend(done._ids)
            if stop:
                break
        return records.browse(processed)

    def run_batch_in_transaction(self, batch: M, savepoint: bool) -> tuple[M, bool]:
        """Process a locked batch.

        Return the processed records and whether to stop.
        """
        env = batch.env
        if not savepoint:
            self.process(batch)
            self.mark_ok(batch)
            return batch, False
        try:
            with env.cr.savepoint():
                self.process(batch)
                self.mark_ok(batch)
            return batch, False
        except Exception as exception:  # noqa: BLE001
            try:
                with env.cr.savepoint():
                    action = self.error_handler(batch, exception)
            except Exception:  # noqa: BLE001
                self.record_errors(batch, exception)
                env.flush_all()
                return batch.browse(), False
            if action is ErrorAction.RetrySplit:
                if len(batch) < 2:
                    raise
                processed = []
                for record in batch:
                    done, stop = self.run_batch_in_transaction(record, savepoint=True)
                    processed.extend(done._ids)
                    if stop:
                        return batch.browse(processed), True
                return batch.browse(processed), False
            self.record_errors(batch, exception)
            return batch.browse(), action is ErrorAction.StopProcessing

    # ------------------------------------------------------------
    # cron

    def search_query(self, model: BaseModel, domain: Domain, order: str | None, limit: int | None):
        query = model._search(domain, order=order, limit=limit)
        if self.has_errors(model.env):
            query.add_where(model.env['ir.job.error']._backoff_sql(self.model_name, self.process_name, query.table.id))
        if self.skip_ids:
            query.add_where(SQL("%s != ALL(%s)", query.table.id, list(self.skip_ids)))
        return query

    def skip_unchanged(self, batch: M) -> None:
        """Remember the records which are still queued after processing."""
        batch.invalidate_recordset()
        if unchanged := batch.exists().filtered_domain(self.precondition):
            _logger.warning("%s: records still queued after processing: %s", self.identifier, unchanged)
            self.skip_ids.update(unchanged._ids)

    def run_cron(self, model: BaseModel, domain: Domain, limit: int, order: str | None, compute_remaining: bool) -> None:
        domain = (Domain(domain) & self.precondition).optimize_full(model)
        order = order or model._order
        env = model.env
        self.skip_ids.clear()
        remaining_time = float('inf')
        more = False

        if limit > self.batch_size:
            # Find many records at once, useful when the search is costly,
            # then split them into batches.
            first = True
            while remaining_time:
                query = self.search_query(model, domain, order, limit)
                records = model.browse(query.get_result_ids())
                if not records:
                    break
                if first and compute_remaining:
                    remaining = len(records) if len(records) < limit else len(self.search_query(model, domain, order=None, limit=None))
                    remaining_time = self._commit(env, remaining=remaining)
                first = False
                records = self.record_sorter(records.filtered_domain(self.precondition))
                for batch in split_every(self.batch_size, records._ids, records.browse):
                    if not (batch := self._lock(batch)):
                        continue
                    remaining_time = self.run_batch_with_commit(batch)
                    if not remaining_time:
                        break
                self.skip_ids.update(records._ids)
                if len(records) < limit:
                    break
            else:
                more = True
        else:
            # Find and lock the next batch at once.
            if compute_remaining:
                query = self.search_query(model, domain, None, None)
                remaining_time = self._commit(env, remaining=len(query))
            lock = SQL("FOR NO KEY UPDATE SKIP LOCKED") if self.allow_referencing else SQL("FOR UPDATE SKIP LOCKED")
            while remaining_time:
                query = self.search_query(model, domain, order, self.batch_size)
                rows = env.execute_query(SQL("%s %s", query.select(), lock))
                if not rows:
                    break
                batch = model.browse(row[0] for row in rows)
                batch = self.record_sorter(batch)
                remaining_time = self.run_batch_with_commit(batch)
            else:
                more = True

        if more and not compute_remaining:
            query = self.search_query(model, domain, order, 1)
            if query.get_result_ids():
                self._commit(env, remaining=1)  # flag to continue


processing_state = ContextVar[ProcessingState | None]('processing_state', default=None)


def get_processing_state[M: BaseModel](model: M, process_name: str) -> ProcessingState[M]:
    state = processing_state.get()
    if state is None:
        raise RuntimeError("Trying to call directly the process function, use the process API")
    if not state.matches(model, process_name):
        raise RuntimeError(f"Invalid records passed, expecting {state.model_name}.{state.process_name}")
    return state


@contextlib.contextmanager
def ready_processing_state[M: BaseModel](model: M, process_name: str, *, batch_size: int | None = None) -> typing.Generator[ProcessingState[M]]:
    """Run the process: reuse the running state for nested calls."""
    state = processing_state.get()
    if state is not None:
        if not state.matches(model, process_name):
            raise RuntimeError(f"Already running {state}")
        if batch_size not in (None, state.batch_size):
            _logger.warning("Got a batch size when starting %s", state)
        yield state
        return

    state = ProcessingState(model, process_name)
    reset_token = processing_state.set(state)
    try:
        if batch_size and batch_size != state.batch_size:
            if state.batch_size < 2:
                raise ValueError(f"Cannot set batch_size on {state}")
            state.batch_size = batch_size
        state.precondition = state.precondition.optimize_dynamic(model)
        yield state
    except Exception as exc:
        exc.add_note(f"failing {state.identifier}")
        state.release_resource(type(exc), exc, exc.__traceback__)
    finally:
        state.release_resource()
        processing_state.reset(reset_token)


class process:
    """Namespace of the functions to run processes."""

    StopProcessing = ErrorAction.StopProcessing
    RetrySplit = ErrorAction.RetrySplit

    def __new__(cls):
        raise RuntimeError("process is just a namespace")

    @staticmethod
    def check(records: BaseModel, process_name: str) -> None:
        """Check that we are running the process (optional guard)."""
        state = get_processing_state(records, process_name)
        if state.batch_size == 1:
            records.ensure_one()

    @staticmethod
    def resource(records: BaseModel, process_name: str, *, key=None, set_resource=SENTINEL) -> typing.Any:
        """Get the resource of the running process for the key, or set it.

        Without ``set_resource``, return the resource if it was set for the
        key, else None. With ``set_resource``, release the current resource
        and set the new one for the key; return it.

        The resource is kept while processing the next batches. It is released
        (``__exit__`` if it is a context manager) when another one is set, when
        a batch fails, or at the end of the run. It outlives commits, so it
        must not hold an environment or a cursor.
        """
        state = get_processing_state(records, process_name)
        if set_resource is not SENTINEL:
            return state.set_resource(set_resource, key)
        return state.get_resource(key)

    @staticmethod
    def run_try_now(records: BaseModel, process_name: str, *, raise_on_error: bool = False, batch_size: int | None = None) -> int:
        """Process the queued records now, in the current transaction.

        Each batch is processed in a savepoint, and failures are passed to the
        error handler. With ``raise_on_error``, there is no savepoint and
        exceptions are propagated as is.
        Return the number of processed records.
        """
        with ready_processing_state(records, process_name, batch_size=batch_size) as state:
            env = records.env(user=state.get_cron(records).user_id, context={})
            records = records.with_env(env)
            processed = state.run_records_in_transaction(records, savepoint=not raise_on_error)
            return len(processed)

    @staticmethod
    def after_request(records: BaseModel, process_name: str, *, max_execution_time: float = 15.0, trigger: bool = True) -> None:
        """Process the queued records after the current request.

        The records are processed after the response is sent, in a new
        cursor, committing after each batch. With ``trigger``, the cron job is
        triggered in case of failure; the trigger is deleted when all the
        records are processed. In tests, the records are processed immediately
        in the current transaction.
        """
        from odoo.modules.module import current_test  # noqa: PLC0415

        if max_execution_time <= 0.0:
            raise ValueError("max_exeuction_time must be positive")
        if current_test:
            process.run_try_now(records, process_name)
            return
        state = ProcessingState(records, process_name)
        ids = records.filtered_domain(state.precondition)._ids
        if not ids:
            return

        callbacks = records.env['ir.http'].post_request
        if (todo := callbacks.data.get(state.identifier)) is not None:
            todo.update(ids)
            return
        callbacks.data[state.identifier] = todo = OrderedSet(ids)
        trigger_id = state.get_cron(records)._trigger(coalesce=1).id if trigger else None

        db_name = records.env.registry.db_name
        model_name = state.model_name
        end_time = time.monotonic() + max_execution_time
        del state

        def run_after_request():
            if time.monotonic() > end_time:
                return
            try:
                with Registry(db_name).cursor() as cr:
                    model = Environment(cr, SUPERUSER_ID, {})[model_name]
                    with ready_processing_state(model, process_name) as state:
                        state.end_time = end_time
                        cron = state.get_cron(model)
                        records = model.with_user(cron.user_id).browse(todo)
                        remaining_time = state.run_records_with_commit(records)
                        if (
                            trigger_id
                            and remaining_time
                            and not records.exists().filtered_domain(state.precondition)
                            and cron.try_lock_for_update(allow_referencing=True)
                        ):
                            cr.execute(SQL(
                                "DELETE FROM ir_cron_trigger WHERE id IN (SELECT id FROM ir_cron_trigger WHERE id = %s FOR UPDATE SKIP LOCKED)",
                                trigger_id,
                            ))
            except Exception:
                _logger.exception("Error after request for process:%s:%s", model_name, process_name)

        callbacks.add(run_after_request)

    @staticmethod
    def later(records: BaseModel, process_name: str, *, delay: float = 0.0, coalesce: int = 1) -> BaseModel | None:
        """Trigger the cron job to process the queued records.

        :param delay: process the records in that many minutes
        :param coalesce: coalescing window of the trigger, in minutes
        :return: the trigger, or None if there is nothing to process
        """
        state = ProcessingState(records, process_name)
        if not records.filtered_domain(state.precondition):
            return None
        at = datetime.now()
        if delay:
            at += timedelta(minutes=delay)
        return state.get_cron(records)._trigger(at, coalesce=coalesce)

    @staticmethod
    def run_cron(
        model: BaseModel, process_name: str, *,
        search_domain: Domain = Domain.TRUE, search_limit: int = 0, search_order: str | None = None,
        compute_remaining: bool = True, batch_size: int | None = None,
    ) -> None:
        """Process the queue from the cron job.

        :param search_domain: restrict the records to process
        :param search_limit: find that many records at once, then process them
            in batches; useful when the search is costly
        :param search_order: the order to process the records (default: model
            order)
        :param compute_remaining: count the records to process for the cron
            progress
        :param batch_size: override the batch size
        """
        if not model.env.context.get('ir_cron_progress_id'):
            raise RuntimeError("run_cron must be called from a cron job")
        with ready_processing_state(model, process_name, batch_size=batch_size) as state:
            state.run_cron(model, search_domain, search_limit, search_order, compute_remaining)
