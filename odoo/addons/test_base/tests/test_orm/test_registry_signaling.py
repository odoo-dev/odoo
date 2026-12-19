# Part of Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging
import select
from functools import partial
from unittest.mock import patch

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_REPEATABLE_READ

from odoo import api, sql_db
from odoo.modules.registry import Registry
from odoo.orm import signaling
from odoo.orm.signaling import Listener, Segment, get_segment
from odoo.sql_db import db_connect
from odoo.tests import common, tagged
from odoo.tests.common import BaseCase, HttpCase, TransactionCase
from odoo.tests.test_cursor import TestCursor
from odoo.tools.misc import config

ADMIN_USER_ID = common.ADMIN_USER_ID


@tagged('at_install', '-post_install')
class TestOrmCache(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.env.transaction._registry_invalidated:
            raise AssertionError('Registry should not be invalidated when starting this test')

    def test_ormcache(self):
        """ Test the effectiveness of the ormcache() decorator. """
        IMD = self.env['ir.model.data']
        XMLID = 'base.group_no_one'

        # retrieve the cache, its key and stat counter
        from odoo.orm.cache import get_cache_key_counter  # noqa: PLC0415
        self.env.transaction.invalidate_ormcache()
        cache, key, counter = get_cache_key_counter(IMD._xmlid_lookup, XMLID)
        hit = counter.hit
        miss = counter.miss
        tx_hit = counter.tx_hit
        tx_miss = counter.tx_miss
        self.assertNotIn(key, cache)

        # lookup some reference
        self.env.ref(XMLID)
        self.assertEqual(counter.hit, hit)
        self.assertEqual(counter.miss, miss + 1)
        self.assertEqual(counter.tx_hit, tx_hit)
        self.assertEqual(counter.tx_miss, tx_miss + 1)
        self.assertIn(key, cache)

        # lookup again
        self.env.ref(XMLID)
        self.assertEqual(counter.hit, hit + 1)
        self.assertEqual(counter.miss, miss + 1)
        self.assertEqual(counter.tx_hit, tx_hit)
        self.assertEqual(counter.tx_miss, tx_miss + 1)
        self.assertIn(key, cache)

        # lookup again
        self.env.ref(XMLID)
        self.assertEqual(counter.hit, hit + 2)
        self.assertEqual(counter.miss, miss + 1)
        self.assertEqual(counter.tx_hit, tx_hit)
        self.assertEqual(counter.tx_miss, tx_miss + 1)
        self.assertIn(key, cache)

    def test_ormcache_get_value(self):
        """ get_value() returns the cached value without ever computing it,
        and keeps the statistics like a regular lookup. """
        IMD = self.env['ir.model.data']
        XMLID = 'base.group_no_one'
        self.env.transaction.invalidate_ormcache()
        from odoo.orm.cache import get_cache_key_counter  # noqa: PLC0415
        cache, key, counter = get_cache_key_counter(IMD._xmlid_lookup, XMLID)
        hit = counter.hit
        miss = counter.miss
        tx_hit = counter.tx_hit
        tx_miss = counter.tx_miss

        self.assertEqual(IMD._xmlid_lookup.__cache__.get_value(IMD, XMLID, cache_default='none'), 'none')
        self.assertNotIn(key, cache, "get_value() should not compute the value")
        self.assertEqual(counter.hit, hit)
        self.assertEqual(counter.miss, miss + 1)
        self.assertEqual(counter.tx_hit, tx_hit)
        self.assertEqual(counter.tx_miss, tx_miss + 1)

        value = IMD._xmlid_lookup(XMLID)
        self.assertEqual(IMD._xmlid_lookup.__cache__.get_value(IMD, XMLID), value)
        self.assertEqual(counter.hit, hit + 1)
        self.assertEqual(counter.miss, miss + 2)
        self.assertEqual(counter.tx_hit, tx_hit)
        self.assertEqual(counter.tx_miss, tx_miss + 1)

    def test_ormcache_invalidation(self):
        transaction = self.env.transaction
        transaction.invalidate_ormcache('default')
        IMD = self.env['ir.model.data']
        lookup = IMD._xmlid_lookup
        XMLID = 'base.group_no_one'

        lookup.__cache__.add_value(IMD, XMLID, cache_value='val1')
        with self.env.cr.savepoint() as sp:
            self.assertEqual(lookup(XMLID), 'val1')
            lookup.__cache__.add_value(IMD, XMLID, cache_value='sp1')
            transaction.invalidate_ormcache('default')
            self.assertNotIn(lookup(XMLID), ('val1', 'sp1'))  # computed
            sp.rollback()
            self.assertEqual(lookup(XMLID), 'val1')
            lookup.__cache__.add_value(IMD, XMLID, cache_value='sp2')
        self.assertEqual(lookup(XMLID), 'sp2')

        with self.env.cr.savepoint() as sp:
            transaction.invalidate_ormcache('default')
            sp.rollback()
        self.assertEqual(lookup(XMLID), 'sp2')
        with self.env.cr.savepoint() as sp:
            transaction.invalidate_ormcache('default')
        self.assertNotIn(lookup(XMLID), ('val1', 'sp1'))  # computed


class TestSignalingSegment(BaseCase):
    def segment(self, slots=64):
        return Segment(['registry', 'default', 'assets'], slots=slots)

    def test_allocate(self):
        segment = self.segment()
        self.assertEqual(segment.find('db1'), -1)
        slot = segment.allocate('db1')
        self.assertEqual(segment.find('db1'), slot)
        self.assertEqual(segment.allocate('db1'), slot)
        self.assertEqual(segment.find('db1', slot), slot)
        values = segment.read('db1', slot)
        self.assertEqual(len(values), 3)
        self.assertEqual(len(set(values)), 3, "sequences must be unique")
        self.assertEqual(segment.read('db1', slot), values, "reading must not change sequences")
        self.assertIsNone(segment.read('db2', slot))
        self.assertNotEqual(segment.allocate('db2'), slot)

    def test_bump(self):
        segment = self.segment()
        slot = segment.allocate('db1')
        other_slot = segment.allocate('db2')
        registry, default, assets = segment.read('db1', slot)
        other_values = segment.read('db2', other_slot)

        sequences = segment.bump('db1', ['assets', 'unknown'])
        self.assertEqual(list(sequences), ['assets'])
        self.assertEqual(segment.read('db1', slot), (registry, default, sequences['assets']))
        self.assertNotEqual(sequences['assets'], assets)
        self.assertEqual(segment.read('db2', other_slot), other_values)

        self.assertEqual(segment.bump('db3', ['assets']), {}, "no slot, nothing to bump")
        self.assertEqual(segment.find('db3'), -1)

        segment.bump_all('registry')
        self.assertNotEqual(segment.read('db1', slot)[0], registry)
        self.assertNotEqual(segment.read('db2', other_slot)[0], other_values[0])
        self.assertEqual(segment.read('db2', other_slot)[1:], other_values[1:])

    def test_reassign(self):
        """ When all the slots are taken, the least recently used one is
        reassigned, with new sequences. """
        segment = self.segment(slots=4)
        db_names = [f'db{i}' for i in range(5)]
        slots = {}
        values = {}
        for db_name in db_names[:4]:
            slots[db_name] = segment.allocate(db_name)
            values[db_name] = segment.read(db_name, slots[db_name])
        self.assertEqual(len(set(slots.values())), 4)

        used = {db_name: i for i, db_name in enumerate(db_names[:4])}
        for db_name, slot in slots.items():
            segment.words[segment._offset(slot) + 1] = used[db_name]

        slot = segment.allocate('db4')
        self.assertEqual(slot, slots['db0'], "least recently used slot is reassigned")
        self.assertEqual(segment.find('db0'), -1)
        self.assertIsNone(segment.read('db0', slot))
        new_values = segment.read('db4', slot)
        self.assertFalse(set(new_values) & set(values['db0']), "sequences must not be reused")

        # db0 gets another slot, with new sequences
        slot = segment.allocate('db0')
        self.assertFalse(set(segment.read('db0', slot)) & set(values['db0']))

    def notify(self, db_name, names):
        with db_connect(config['db_system']).cursor() as cr:
            signaling.notify(cr, db_name, names)

    def test_listener(self):
        segment = self.segment()
        slot = segment.allocate(common.get_db_name())
        listener = Listener(segment)
        if not listener.connect():
            self.skipTest("Cannot listen to notifications")
        self.addCleanup(listener.close)
        registry, default, assets = segment.read(common.get_db_name(), slot)

        # notifications from the same instance are ignored
        with patch.object(segment, 'instance', get_segment().instance):
            self.notify(common.get_db_name(), ['assets'])
            select.select([listener], [], [], 5)
            listener.process()
        self.assertEqual(segment.read(common.get_db_name(), slot), (registry, default, assets))

        with self.assertLogs('odoo.registry') as logs:
            self.notify(common.get_db_name(), ['assets'])
            self.notify('unknown_database', ['default'])
            select.select([listener], [], [], 5)
            listener.process()
        self.assertEqual(logs.output, [
            f"INFO:odoo.registry:Signaling: {common.get_db_name()!r} invalidated by another instance: ['assets']",
        ])
        new_registry, new_default, new_assets = segment.read(common.get_db_name(), slot)
        self.assertEqual((new_registry, new_default), (registry, default))
        self.assertNotEqual(new_assets, assets)

        # a reconnection bumps all registries, as notifications may be lost
        with self.assertLogs('odoo.registry', 'INFO'):
            self.assertTrue(listener.connect())
        self.assertNotEqual(segment.read(common.get_db_name(), slot)[0], registry)


@tagged('-at_install', 'post_install')
class TestOrmCacheSignaling(BaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # do not retry, these tests must always succeed the first time and avoid
        # an autoretry hidding errors
        cls._retry = False
        cls.registry = Registry(common.get_db_name())
        assert cls.registry.ready, "Registry must be ready for this test to run."

    def setUp(self):
        super().setUp()
        self.cr = self.cursor()
        self.addCleanup(self.cr.close)
        self.transaction = api.Environment(self.cr, api.SUPERUSER_ID, {}).transaction

        def simulated_commit():
            # similar to flushing_cursor, but specific for this case with no support for test cursor
            cr = self.cr
            with cr.transaction.committing():
                pass  # no real commit

        assert not self._registry_patched, "registry must not be patched"
        self.patch(self.cr, 'commit', simulated_commit)
        # flush once to set the nextval from the sequence
        self.transaction.invalidate_ormcache('default')
        self.transaction.invalidate_ormcache('assets')
        self.cr.commit()
        self.old_sequences = self.transaction._registry_caches__.copy()
        self.addCleanup(self.registry.registry_caches__.update, self.registry.registry_caches__.copy())
        self.assertFalse(self.cache_invalidated)

    @property
    def cache_invalidated(self):
        return {
            name for name, data in self.transaction.ormcaches__.items()
            if data.parent is None
            and '.' not in name
        }

    def test_invalidation(self):
        transaction = self.transaction
        self.assertEqual(self.cache_invalidated, set())
        transaction.invalidate_ormcache()
        transaction.invalidate_ormcache('templates')
        self.assertEqual(self.cache_invalidated, {'default', 'templates'})
        transaction.reset()
        self.assertEqual(self.cache_invalidated, set())
        transaction.invalidate_ormcache('assets')
        self.assertEqual(self.cache_invalidated, {'assets'})
        transaction.reset()
        self.assertEqual(self.cache_invalidated, set())

    def test_signaling_01_single(self):
        transaction = self.transaction
        registry = self.registry

        with self.assertLogs('odoo.registry') as logs:
            transaction.invalidate_ormcache('assets')
            self.assertEqual(self.cache_invalidated, {'assets'})
            self.cr.commit()
            self.assertFalse(self.cache_invalidated)

        self.assertEqual(
            logs.output,
            ["INFO:odoo.registry:Caches invalidated, signaling: ['assets']"],
        )

        for key, (value, _data) in self.old_sequences.items():
            if key == 'assets':
                self.assertNotEqual(value, registry.registry_caches__[key][0], "Assets cache sequence should have changed")
            elif '.' not in key:  # sequences of sub-caches don't matter
                self.assertEqual(value, registry.registry_caches__[key][0], f"other registry sequence shouldn't have changed {key}")

        with self.assertNoLogs(None, None):  # the registry sequence should be up to date on the same worker
            transaction.reset()

        # simulate other worker state

        registry.registry_caches__.update(self.old_sequences)

        with self.assertLogs() as logs:
            transaction.reset()
        self.assertEqual(
            logs.output,
            ["INFO:odoo.registry:Invalidating caches after signaling: ['assets', 'templates.cached_values']"],
        )

    def test_signaling_01_multiple(self):
        transaction = self.transaction
        registry = self.registry

        with self.assertLogs('odoo.registry') as logs:
            transaction.invalidate_ormcache('assets')
            transaction.invalidate_ormcache('default')
            self.assertEqual(self.cache_invalidated, {'assets', 'default'})
            self.cr.commit()
            self.assertFalse(self.cache_invalidated)

        self.assertEqual(
            logs.output,
            [
                "INFO:odoo.registry:Caches invalidated, signaling: ['assets', 'default']",
            ],
        )

        for key, (value, _data) in self.old_sequences.items():
            if key in ('assets', 'default'):
                self.assertNotEqual(value, registry.registry_caches__[key][0], "Assets and default cache sequence should have changed")
            elif '.' not in key:  # sequences of sub-caches don't matter
                self.assertEqual(value, registry.registry_caches__[key][0], f"other registry sequence shouldn't have changed {key}")

        with self.assertNoLogs(None, None):  # the registry sequence should be up to date on the same worker
            transaction.reset()

        # simulate other worker state

        registry.registry_caches__.update(self.old_sequences)

        with self.assertLogs() as logs:
            transaction.reset()
        self.assertEqual(
            logs.output,
            ["INFO:odoo.registry:Invalidating caches after signaling: ['assets', 'default', 'templates.cached_values']"],
        )


class TestOrmCacheSignalingRaw(BaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # do not retry, these tests must always succeed the first time and avoid
        # an autoretry hidding errors
        cls._retry = False
        cls.registry = Registry(common.get_db_name())

    def test_signaling_after_hooks(self):
        """ The transaction following a commit or a rollback starts after the
        hooks, so that it sees what they committed in other cursors, including
        the invalidation of caches. """
        def hook():
            with self.registry.cursor() as hook_cr:
                api.Environment(hook_cr, api.SUPERUSER_ID, {}).transaction.invalidate_ormcache()
                hook_cr.execute("UPDATE res_users SET login = login WHERE id = %s", [api.SUPERUSER_ID])

        def commit(cr):
            cr.postcommit.add(hook)
            cr.commit()

        def rollback(cr):
            cr.postrollback.add(hook)
            cr.rollback()

        for end_transaction in (commit, rollback):
            with self.subTest(end_transaction.__name__), self.registry.cursor() as cr:
                # the transaction checks the signaling, hence takes a snapshot, on reset
                IMD = api.Environment(cr, api.SUPERUSER_ID, {})['ir.model.data']
                IMD._xmlid_lookup('base.group_no_one')
                end_transaction(cr)
                # SerializationFailure if the snapshot predates the hook
                cr.execute("UPDATE res_users SET login = login WHERE id = %s", [api.SUPERUSER_ID])
                self.assertEqual(IMD._xmlid_lookup.__cache__.get_value(IMD, 'base.group_no_one', cache_default='none'), 'none')


@tagged('at_install', '-post_install')
class TestRealCursor(BaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.registry = Registry(common.get_db_name())

    def test_execute_bad_params(self):
        """
        Try to use iterable but non-list or int params in query parameters.
        """
        with self.cursor() as cr:
            with self.assertRaises(ValueError):
                cr.execute("SELECT id FROM res_users WHERE login=%s", 'admin')
            with self.assertRaises(ValueError):
                cr.execute("SELECT id FROM res_users WHERE id=%s", 1)
            with self.assertRaises(ValueError):
                cr.execute("SELECT id FROM res_users WHERE id=%s", '1')

    def test_using_closed_cursor(self):
        with self.cursor() as cr:
            cr.close()
            with self.assertRaises(psycopg2.InterfaceError):
                cr.execute("SELECT 1")

    def test_multiple_close_call_cursor(self):
        cr = self.cursor()
        cr.close()
        cr.close()

    def test_transaction_isolation_cursor(self):
        with self.cursor() as cr:
            self.assertEqual(cr.connection.isolation_level, ISOLATION_LEVEL_REPEATABLE_READ)

    def test_has_db_replica_is_bool(self):
        with patch.dict(config.options, {'db_replica_host': '1.1.1.1'}):
            self.assertIs(config.has_db_replica, True)

    def test_failed_cursor_does_not_leak(self):
        pool = sql_db._Pool
        used_before = len(pool._used_connections)
        with self.assertRaises(ValueError):
            db_connect(common.get_db_name()).cursor(readonly='not a valid value')
        self.assertEqual(len(pool._used_connections), used_before)

    def test_connection_readonly(self):
        # even without db_replica, we expect the connection to be readonly for consistency
        with self.registry.cursor(readonly=False) as cr:
            cr.execute('SHOW transaction_read_only')
            self.assertEqual(cr.fetchone(), ('off',))
            self.assertFalse(cr._cnx.readonly)

        with self.registry.cursor(readonly=True) as cr:
            cr.execute('SHOW transaction_read_only')
            self.assertEqual(cr.fetchone(), ('on',))
            self.assertTrue(cr._cnx.readonly)

    def test_locked_registry_no_transaction(self):
        from odoo.orm.environments import Transaction  # noqa: PLC0415
        with self.registry.cursor() as cr:
            with (
                patch.object(Transaction, '_check_signaling', side_effect=AssertionError),
                self.assertRaises(AssertionError),
            ):
                api.Environment(cr, api.SUPERUSER_ID, {})
            self.assertIsNone(cr.transaction, "Failing to check signaling must not set a Transaction")


@tagged('at_install', '-post_install')
class TestHTTPCursor(HttpCase):
    def test_cursor_keeps_readwriteness(self):
        for has_db_replica in (True, False):
            for readonly in (True, False):
                with (self.subTest(has_db_replica=has_db_replica, readonly=readonly),
                      patch('odoo.tools.config.configmanager.has_db_replica', has_db_replica)):
                    with self.env.registry.cursor(readonly=readonly) as cr:
                        self.assertEqual(cr.readonly, readonly)
                        cr.execute("SELECT 1")
                        cr.rollback()
                        self.assertEqual(cr.readonly, readonly)
                        cr.execute("SELECT 1")
                        cr.commit()
                        self.assertEqual(cr.readonly, readonly)

    def test_call_kw_readonly(self):
        self.authenticate('admin', 'admin')
        self.env.user.partner_id.id

        # a generic patcher to check if the method was called with a readonly cursor or not.
        def return_readonly(self, *args, **kwargs):
            return ['ok', self.env.cr.readonly]

        with patch.object(self.env.registry['test_orm.partner'], 'read', return_readonly):
            result_read = self.url_open('/web/dataset/call_kw', data=json.dumps({
                "params": {
                    'model': 'test_orm.partner',
                    'method': 'read',
                    'args': [self.env.user.partner_id.id, ['name']],
                    'kwargs': {},
                },
            }), headers={"Content-Type": "application/json"})
            self.assertEqual(result_read.status_code, 200)
            ok, readonly = result_read.json()['result']
            self.assertEqual(ok, 'ok')
            self.assertEqual(readonly, True, 'Call to read are expecte to be read only')

        with patch.object(self.env.registry['test_orm.partner'], 'write', return_readonly):
            result_write = self.url_open('/web/dataset/call_kw', data=json.dumps({
                "params": {
                    'model': 'test_orm.partner',
                    'method': 'write',
                    'args': [self.env.user.partner_id.id, {'name': 'Urgo'}],
                    'kwargs': {},
                },
            }), headers={"Content-Type": "application/json"})
            self.assertEqual(result_write.status_code, 200)
            ok, readonly = result_write.json()['result']
            self.assertEqual(ok, 'ok')
            self.assertEqual(readonly, False, 'Call to write are expecte to be read write')


@tagged('at_install', '-post_install')
class TestTestCursor(common.TransactionCase):
    def setUp(self):
        super().setUp()
        # make the registry in test mode
        self.enterContext(self.enter_registry_test_mode())
        # now we make a test cursor for self.cr
        self.cr = self.registry.cursor()
        self.addCleanup(self.cr.close)
        self.env = api.Environment(self.cr, api.SUPERUSER_ID, {})
        self.record = self.env['test_orm.partner'].create({'name': 'Foo'})

    def write(self, record, value):
        record.email = value

    def flush(self, record):
        record.flush_model(['email'])

    def check(self, record, value):
        # make sure to fetch the field from the database
        record.invalidate_recordset()
        self.assertEqual(record.email, value)

    def test_single_cursor(self):
        """ Check the behavior of a single test cursor. """
        self.assertIsInstance(self.cr, TestCursor)
        self.write(self.record, 'A')
        self.cr.commit()

        self.write(self.record, 'B')
        self.cr.rollback()
        self.check(self.record, 'A')

        self.write(self.record, 'C')
        self.cr.rollback()
        self.check(self.record, 'A')

    def test_sub_commit(self):
        """ Check the behavior of a subcursor that commits. """
        self.assertIsInstance(self.cr, TestCursor)
        self.write(self.record, 'A')
        self.cr.commit()

        self.write(self.record, 'B')
        self.flush(self.record)

        # check behavior of a "sub-cursor" that commits
        with self.registry.cursor() as cr:
            self.assertIsInstance(cr, TestCursor)
            record = self.record.with_env(self.env(cr=cr))
            self.check(record, 'B')
            self.write(record, 'C')

        self.check(self.record, 'C')

        self.cr.rollback()
        self.check(self.record, 'A')

    def test_sub_rollback(self):
        """ Check the behavior of a subcursor that rollbacks. """
        self.assertIsInstance(self.cr, TestCursor)
        self.write(self.record, 'A')
        self.cr.commit()

        self.write(self.record, 'B')
        self.flush(self.record)

        # check behavior of a "sub-cursor" that rollbacks
        with self.assertRaises(ValueError):
            with self.registry.cursor() as cr:
                self.assertIsInstance(cr, TestCursor)
                record = self.record.with_env(self.env(cr=cr))
                self.check(record, 'B')
                self.write(record, 'C')
                raise ValueError(42)

        self.check(self.record, 'B')

        self.cr.rollback()
        self.check(self.record, 'A')

    def test_interleaving(self):
        """If test cursors are retrieved independently it becomes possible for
        the savepoint operations to be interleaved (especially as some are lazy
        e.g. the request cursor, so cursors might be semantically nested but
        technically interleaved), and for them to commit one another:

        .. code-block:: sql

            SAVEPOINT A
            SAVEPOINT B
            RELEASE SAVEPOINT A
            RELEASE SAVEPOINT B -- "savepoint b does not exist"
        """
        a = self.registry.cursor()
        b = self.registry.cursor()
        # This forces the savepoint to be created
        a.execute("SELECT 1")
        b.execute("SELECT 1")
        # `a` should warn that it found un-closed cursor `b` when trying to close itself
        with self.assertLogs('odoo.sql_db', level=logging.WARNING) as cm:
            a.close()
        [msg] = cm.output
        self.assertIn('WARNING:odoo.sql_db:Found different un-closed cursor', msg)
        # avoid a warning on teardown (when self.cr finds a still on the stack)
        # as well as ensure the stack matches our expectations
        with self.assertRaises(psycopg2.errors.InvalidSavepointSpecification):
            with self.assertLogs('odoo.sql_db', level=logging.WARNING) as cm:
                b.close()

    def test_borrow_connection(self):
        """Tests the behavior of the postgresql connection pool recycling/borrowing"""
        origin_db_port = config['db_port']
        if not origin_db_port and hasattr(self.env.cr._cnx, 'info'):
            # Check the edge case of the db port set,
            # which is set as an integer in our DSN/connection_info
            # but as string in the DSN of psycopg2
            # The connections must be recycled/borrowed when the db_port is set
            # e.g
            # `connection.dsn`
            # {'database': '14.0', 'port': 5432, 'sslmode': 'prefer'}
            # must match
            # `cr._cnx.dsn`
            # 'port=5432 sslmode=prefer dbname=14.0'
            config['db_port'] = self.env.cr._cnx.info.port

        cursors = []
        try:
            connection = db_connect(self.cr.dbname)

            # Case #1: 2 cursors, both opened/used, do not recycle/borrow.
            # The 2nd cursor must not use the connection of the 1st cursor as it's used (not closed).
            cursors.append(connection.cursor())
            cursors.append(connection.cursor())
            # Ensure the port is within psycopg's dsn, as explained in an above comment,
            # we want to test the behavior of the connections borrowing including the port provided in the dsn.
            if config['db_port']:
                self.assertTrue('port=' in cursors[0]._cnx.dsn)
            # Check the connection of the 1st cursor is different than the connection of the 2nd cursor.
            self.assertNotEqual(id(cursors[0]._cnx), id(cursors[1]._cnx))

            # Case #2: Close 1st cursor, open 3rd cursor, must recycle/borrow.
            # The 3rd must recycle/borrow the connection of the 1st one.
            cursors[0].close()
            cursors.append(connection.cursor())
            # Check the connection of this 3rd cursor uses the connection of the 1st cursor that has been closed.
            self.assertEqual(id(cursors[0]._cnx), id(cursors[2]._cnx))

        finally:
            # Cleanups:
            # - Close the cursors which have been left opened
            # - Reset the config `db_port`
            for cursor in cursors:
                if not cursor.closed:
                    cursor.close()
            config['db_port'] = origin_db_port


@tagged('at_install', '-post_install')
class TestCursorHooks(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.log = []

    def prepare_hooks(self, cr):
        self.log.clear()
        cr.precommit.add(partial(self.log.append, 'preC'))
        cr.postcommit.add(partial(self.log.append, 'postC'))
        cr.prerollback.add(partial(self.log.append, 'preR'))
        cr.postrollback.add(partial(self.log.append, 'postR'))
        self.assertEqual(self.log, [])

    def test_hooks_on_cursor(self):
        cr = self.registry.cursor()

        # check hook on commit()
        self.prepare_hooks(cr)
        cr.commit()
        self.assertEqual(self.log, ['preC', 'postC'])

        # check hook on flush(), then on rollback()
        self.prepare_hooks(cr)
        cr.flush()
        self.assertEqual(self.log, ['preC'])
        cr.rollback()
        self.assertEqual(self.log, ['preC', 'preR', 'postR'])

        # check hook on close()
        self.prepare_hooks(cr)
        cr.close()
        self.assertEqual(self.log, ['preR', 'postR'])

    def test_hooks_on_testcursor(self):
        self.enterContext(self.enter_registry_test_mode())

        cr = self.registry.cursor()

        # check hook on commit()
        self.prepare_hooks(cr)
        cr.commit()
        self.assertEqual(self.log, ['preC', 'postC'])

        # check hook on flush(), then on rollback()
        self.prepare_hooks(cr)
        cr.flush()
        self.assertEqual(self.log, ['preC'])
        cr.rollback()
        self.assertEqual(self.log, ['preC', 'preR', 'postR'])

        # check hook on close()
        self.prepare_hooks(cr)
        cr.close()
        self.assertEqual(self.log, ['preR', 'postR'])


@tagged('at_install', '-post_install')
class TestCursorHooksTransactionCaseCleanup(common.TransactionCase):
    """Check savepoint cases handle commit hooks properly."""
    @staticmethod
    def initial_callback():
        pass

    @staticmethod
    def other_callback():
        pass

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cr = cls.env.cr
        cls.callback_names = ['precommit', 'postcommit', 'prerollback', 'postrollback']
        cls.callbacks = [cr.precommit, cr.postcommit, cr.prerollback, cr.postrollback]

        for callback, name in zip(cls.callbacks, cls.callback_names):
            callback.data[f'test_cursor_hooks_{name}'] = ['keep']
            callback.add(cls.initial_callback)

    def assertHookData(self):
        for callback, name in zip(self.callbacks, self.callback_names):
            if name == 'precommit':
                self.assertFalse(callback._funcs, "precommit is flushed for savepoint between tests")
                self.assertFalse(callback.data)
                continue
            self.assertEqual(
                callback.data[f'test_cursor_hooks_{name}'],
                ['keep'],
                f"{name} failed to clean up between transaction tests",
            )
            self.assertIn(self.initial_callback, callback._funcs)
            self.assertNotIn(self.other_callback, callback._funcs)

    def test_1_isolation(self):
        self.assertHookData()
        for callback, name in zip(self.callbacks, self.callback_names):
            if name == 'precommit':
                callback.data['test_cursor_hooks_precommit'] = []
            callback.data[f'test_cursor_hooks_{name}'].append("don't keep")
            callback.add(self.other_callback)

    def test_2_isolation(self):
        self.assertHookData()
        for callback in self.callbacks:
            callback.run()

    def test_3_isolation(self):
        self.assertHookData()
        for callback in self.callbacks:
            callback.clear()

    def test_4_isolation(self):
        self.assertHookData()
        self.env.transaction.clear()

    def test_5_isolation(self):
        self.assertHookData()
