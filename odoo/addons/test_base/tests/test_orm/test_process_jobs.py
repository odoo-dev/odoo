from datetime import timedelta
from unittest.mock import patch

from odoo import api
from odoo.exceptions import UserError
from odoo.orm.process_jobs import ProcessingState, processing_state
from odoo.tests import TransactionCase
from odoo.tools import mute_logger

from odoo.addons.test_base.models.test_async import RESOURCE_LOG


class TestProcessJobs(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env['test_orm.async']
        cls.cron = cls.env.ref('test_base.ir_cron_test_orm_async')

    def setUp(self):
        super().setUp()
        RESOURCE_LOG.clear()

    def create(self, *vals_list, model=None):
        model = model if model is not None else self.Model
        return model.create([
            {'name': f'r{index}', 'sequence': index, **vals}
            for index, vals in enumerate(vals_list)
        ])

    def errors(self, records):
        return self.env['ir.job.error'].search([
            ('res_model', '=', records._name),
            ('process_name', '=', '_process_item'),
            ('res_id', 'in', records.ids),
        ])

    def run_now(self, records, **kw):
        with mute_logger('odoo.orm.process_jobs'):
            return api.process.run_try_now(records, '_process_item', **kw)

    # ------------------------------------------------------------
    # declaration and guard

    def test_invalid_process(self):
        with self.assertRaises(TypeError):
            ProcessingState(self.Model, '_unknown')
        with self.assertRaises(ValueError):
            ProcessingState(self.Model, '')

    def test_direct_call_guard(self):
        records = self.create({})
        with self.assertRaises(RuntimeError):
            records._process_item()

    def test_precondition_override(self):
        records = self.create({}, {'name': 'skip'})
        self.assertEqual(self.run_now(records), 1)
        self.assertEqual(records.mapped('state'), ['done', 'todo'])

    # ------------------------------------------------------------
    # run_now

    def test_run_now(self):
        records = self.create({}, {}, {}, {'state': 'done'})
        self.assertEqual(self.run_now(records), 3)
        self.assertEqual(records.mapped('state'), ['done'] * 4)
        self.assertEqual(records.mapped('process_count'), [1, 1, 1, 0])
        self.assertEqual(records.mapped('batch_len'), [2, 2, 1, 0])
        self.assertIsNone(processing_state.get())

    def test_run_now_batch_size(self):
        records = self.create({}, {}, {})
        self.run_now(records, batch_size=3)
        self.assertEqual(records.mapped('batch_len'), [3, 3, 3])

    def test_run_now_env(self):
        records = self.create({})
        admin = self.env.ref('base.user_admin')
        self.run_now(records.with_user(admin).with_context(lang='en_US', foo=1))
        self.assertEqual(records.last_uid, self.cron.user_id.id)
        self.assertEqual(records.last_context, '')

    def test_run_now_raise_on_error(self):
        records = self.create({'fail': True})
        with self.assertRaises(ValueError):
            api.process.run_try_now(records, '_process_item', raise_on_error=True)

    def test_reentrancy(self):
        nested = self.create({})
        records = self.create({'nested_id': nested.id})
        self.run_now(records)
        self.assertEqual((records + nested).mapped('state'), ['done', 'done'])
        self.assertIsNone(processing_state.get())
        self.assertEqual(RESOURCE_LOG, [('enter', False), ('exit', False, None)])

    # ------------------------------------------------------------
    # errors

    def test_error_skip(self):
        records = self.create({}, {'fail': True}, {}, {})
        self.assertEqual(self.run_now(records), 2)
        self.assertEqual(records.mapped('state'), ['todo', 'todo', 'done', 'done'])
        self.assertEqual(records.mapped('error_count'), [1, 1, 0, 0])
        errors = self.errors(records)
        self.assertEqual(sorted(errors.mapped('res_id')), records[:2].ids)
        self.assertEqual(errors.mapped('attempt_count'), [1, 1])
        self.assertEqual(errors.mapped('state'), ['retry', 'retry'])
        self.assertIn('ValueError', errors[0].error_type)
        self.assertIn('failing r1', errors[0].traceback)

    def test_error_split(self):
        records = self.create({'on_error': 'split'}, {'fail': True, 'on_error': 'split'}, {})
        self.assertEqual(self.run_now(records), 2)
        self.assertEqual(records.mapped('state'), ['done', 'todo', 'done'])
        self.assertEqual(records.mapped('error_count'), [1, 2, 0])
        self.assertEqual(self.errors(records).res_id, records[1].id)

    def test_error_stop(self):
        records = self.create({'fail': True, 'on_error': 'stop'}, {}, {})
        self.assertEqual(self.run_now(records), 0)
        self.assertEqual(records.mapped('state'), ['todo'] * 3)
        self.assertEqual(len(self.errors(records)), 2)

    def test_error_raise(self):
        records = self.create({'fail': True, 'on_error': 'raise'})
        with self.assertRaises(ValueError):
            self.run_now(records)

    def test_error_mark(self):
        records = self.create({'fail': True, 'on_error': 'mark'})
        self.run_now(records)
        self.assertEqual(records.state, 'failed')
        self.assertFalse(self.errors(records), "not queued anymore, no error to record")

    def test_error_backoff_dead_and_clear(self):
        records = self.create({'fail': True})
        with patch.object(self.registry['test_orm.async'], '_process_item_max_attempts', 2, create=True):
            self.run_now(records)
            error = self.errors(records)
            self.assertEqual(error.attempt_count, 1)
            self.assertTrue(error.next_attempt_at)
            self.run_now(records)
            self.assertEqual(error.attempt_count, 2)
            self.assertEqual(error.state, 'dead')
            self.assertFalse(error.next_attempt_at)
            self.assertEqual(error.search([('state', 'in', ['dead'])]), error)

        records.fail = False
        self.run_now(records)
        self.assertEqual(records.state, 'done')
        error.invalidate_recordset()
        self.assertEqual(error.state, 'ok')
        self.assertEqual(error.attempt_count, 2)
        self.assertFalse(error.next_attempt_at)
        with self.assertRaises(UserError):
            error.state = 'ok'

    def test_error_retry_action(self):
        records = self.create({'fail': True})
        self.run_now(records)
        error = self.errors(records)
        triggers = self.env['ir.cron.trigger'].search([('cron_id', '=', self.cron.id)])
        error.action_retry()
        self.assertEqual(error.state, 'retry')
        self.assertEqual(error.attempt_count, 1)
        self.assertEqual(error.next_attempt_at, self.env.cr.now())
        self.assertGreater(self.env['ir.cron.trigger'].search_count([('cron_id', '=', self.cron.id)]), len(triggers))

    def test_error_gc(self):
        records = self.create({'fail': True}, {'fail': True}, {'fail': True}, {'fail': True})
        self.run_now(records)
        errors = self.errors(records).sorted('res_id')
        self.env['ir.job.error']._record_success(records._name, '_process_item', records[0].ids)
        (errors[1] + errors[3]).write({'state': 'dead', 'next_attempt_at': False})
        errors.flush_recordset()
        self.env.cr.execute(
            "UPDATE ir_job_error SET write_date = %s WHERE id IN %s",
            [self.env.cr.now() - timedelta(days=8), tuple(errors[:3].ids)],
        )
        self.env['ir.job.error']._gc_job_errors()
        self.assertEqual(errors.exists(), errors[2:], "only old ok and dead errors are deleted")

    # ------------------------------------------------------------
    # resources

    def test_resource(self):
        records = self.create({'group': 'a'}, {'group': 'a'}, {'group': 'b'})
        self.run_now(records)
        self.assertEqual(RESOURCE_LOG, [
            ('enter', 'a'), ('exit', 'a', None),
            ('enter', 'b'), ('exit', 'b', None),
        ])

    def test_resource_error(self):
        records = self.create({'group': 'a', 'fail': True}, {'group': 'a'}, {'group': 'a'})
        self.run_now(records)
        self.assertEqual(RESOURCE_LOG, [
            ('enter', 'a'), ('exit', 'a', ValueError),
            ('enter', 'a'), ('exit', 'a', None),
        ])

    # ------------------------------------------------------------
    # other drivers

    def test_after_request_in_tests(self):
        records = self.create({})
        api.process.after_request(records, '_process_item')
        self.assertEqual(records.state, 'done')

    def test_later(self):
        records = self.create({}, {'state': 'done'})
        trigger = api.process.later(records, '_process_item')
        self.assertEqual(trigger.cron_id, self.cron)
        self.assertIsNone(api.process.later(records[1], '_process_item'))
        trigger = api.process.later(records, '_process_item', delay=90)
        self.assertGreater(trigger.call_at, self.env.cr.now())

    def test_run_cron_outside_cron(self):
        with self.assertRaises(RuntimeError):
            api.process.run_cron(self.Model, '_process_item')

    def test_run_cron(self):
        for limit in (0, 10):
            with self.subTest(limit=limit), self.registry_test_mode(), self.registry.cursor() as cr:
                env = self.env(cr=cr, context={'cron_id': self.cron.id})
                progress = env['ir.cron.progress'].create({'cron_id': self.cron.id})
                model = self.Model.with_env(env)
                model.search([]).state = 'done'
                records = self.create(
                    {'on_error': 'split'},
                    {'fail': True, 'on_error': 'split'},
                    {},
                    {'keep': True},
                    model=model,
                )
                model = model.with_context(ir_cron_progress_id=progress.id)
                with self.assertLogs('odoo.orm.process_jobs', 'WARNING'):
                    model._cron_process_item(limit=limit)
                records.invalidate_recordset()
                self.assertEqual(records.mapped('state'), ['done', 'todo', 'done', 'todo'])
                self.assertEqual(records.mapped('process_count'), [1, 0, 1, 1])
                self.assertEqual(self.errors(records).res_id, records[1].id)
                self.assertEqual(progress.done, 3)

                # the failing record is in backoff, the kept one is processed again
                with mute_logger('odoo.orm.process_jobs'):
                    model._cron_process_item(limit=limit)
                records.invalidate_recordset()
                self.assertEqual(records.mapped('process_count'), [1, 0, 1, 2])
                self.assertEqual(self.errors(records).attempt_count, 1)
