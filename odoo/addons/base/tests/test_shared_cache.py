# Part of Odoo. See LICENSE file for full copyright and licensing details.
import marshal
import os
import warnings
from unittest.mock import patch

from lxml import etree
from markupsafe import Markup

from odoo.orm.cache import get_cache_key_counter, ormcache
from odoo.addons.base.models import ir_qweb
from odoo.exceptions import MissingError, ValidationError
from odoo.tests.common import BaseCase, TransactionCase
from odoo.orm.registry import _REGISTRY_CACHES, SHARED_LRU_SIZE, registry_cache_size
from odoo.tools.lru import LRU
from odoo.tools.shared_memory import HASHTABLE_SLOT, HEADER, SharedMemory


def key(name):
    return ('db', (1,), name)


def get(shm, k):
    try:
        return shm.get(k)
    except KeyError:
        return None


def slot_of(shm, k):
    """ The offset of the slot holding the key ``k``. """
    k_hash = shm._hash(k)
    _written, slots, _resized, _ring_size = shm._layout()
    return next(
        slot for slot in shm._slots(k_hash, slots)
        if HASHTABLE_SLOT.unpack_from(shm.buffer, slot)[0] == k_hash
    )


class TestSharedMemory(BaseCase):

    def test_get_set(self):
        shm = SharedMemory(1 << 20)
        a, b, c = key('a'), key('b'), key('c')
        with self.assertRaises(KeyError):
            shm.get(a)
        shm.set__(a, b'value a')
        shm.set__(b, b'')
        self.assertEqual(shm.get(a), b'value a')
        self.assertEqual(shm.get(b), b'')
        shm.set__(c, bytes(1 << 17))  # more than 10 % of the ring: ignored
        self.assertIsNone(get(shm, c))

    def test_ring(self):
        """ The newest values overwrite the oldest ones. """
        shm = SharedMemory(1 << 20)
        other = SharedMemory(1 << 20)
        other.set__(key('kept'), b'value')
        keys = [key(str(i)) for i in range(100)]
        for k in keys:
            shm.set__(k, bytes(20_000))  # ~47 values in the ring
        found = [get(shm, k) is not None for k in keys]
        self.assertFalse(any(found[:50]))
        self.assertTrue(all(found[60:]))
        self.assertEqual(other.get(key('kept')), b'value', "the other caches are untouched")

    def test_resize(self):
        """ Small values: the hashtable grows once; the values of the old
        hashtable are recovered until the new ring did a turn. """
        shm = SharedMemory(1 << 20)
        slots = shm._layout()[1]
        i = 0
        while not shm._layout()[2]:
            shm.set__(key(i), i)
            i += 1
        before = [n for n in range(i - 1) if get(shm, key(n)) == n]
        _written, new_slots, resized, ring_size = shm._layout()
        self.assertEqual(resized, slots, "the old hashtable is still read")
        self.assertGreater(new_slots, slots)
        self.assertGreater(len(before), (i - 1) * 0.9, "recovered from the old hashtable")

        n = i
        while shm._layout()[2] != new_slots:  # a turn of the new ring
            shm.set__(key(('turn', n)), bytes(1000))
            n += 1
        self.assertLessEqual(n - i, ring_size // 1000 + 1)
        for m in range(10 * new_slots):
            shm.set__(key(('after', m)), m)
        found = sum(get(shm, key(('after', m))) == m for m in range(10 * new_slots - 1000, 10 * new_slots))
        self.assertGreater(found, 950)

    def test_damaged_value(self):
        """ A value being written or overwritten by another process is a miss. """
        shm = SharedMemory(1 << 20)
        a = key('a')
        shm.set__(a, b'value a')
        offset = shm.buffer.rfind(b'value a')
        shm.buffer[offset] = ord('V')
        self.assertIsNone(get(shm, a))
        shm.buffer[offset] = ord('v')
        self.assertEqual(shm.get(a), b'value a')

    def test_forged_slot(self):
        """ The slots may be overwritten by values (e.g. after the hashtable
        grew over the ring): a slot forged with the public key hash, or the
        slot of another server (another secret), is a miss. """
        shm = SharedMemory(1 << 20)
        other = SharedMemory(1 << 20)
        a, b = key('a'), key('b')
        other.set__(b, b'payload')
        shm.set__(a, b'payload')
        s = slot_of(shm, a)
        _hash, length, pos, sign = HASHTABLE_SLOT.unpack_from(shm.buffer, s)
        HASHTABLE_SLOT.pack_into(shm.buffer, s, shm._hash(b), length, pos, sign)
        for s in shm._slots(shm._hash(b), shm._layout()[1]):
            shm.buffer[s:s + HASHTABLE_SLOT.size] = other.buffer[slot_of(other, b):slot_of(other, b) + HASHTABLE_SLOT.size]
        self.assertIsNone(get(shm, b))

    def test_length_out_of_bounds(self):
        """ A length that cannot be the one of a value is a miss, without copying. """
        shm = SharedMemory(1 << 20)
        a = key('a')
        shm.set__(a, b'value a')
        s = slot_of(shm, a)
        k_hash, _length, pos, sign = HASHTABLE_SLOT.unpack_from(shm.buffer, s)
        HASHTABLE_SLOT.pack_into(shm.buffer, s, k_hash, 200_000, pos, sign)  # more than 10 % of the ring
        with patch.object(SharedMemory, 'sign__', side_effect=AssertionError("copied and hashed")):
            self.assertIsNone(get(shm, a))

    def test_not_shareable(self):
        shm = SharedMemory(1 << 20)
        with self.assertRaises(TypeError):
            shm.set__(key(object()), 1)
        with self.assertRaises(TypeError):
            shm.get(key(object()))
        with self.assertRaises(TypeError):
            shm.set__(key('a'), object())

    def test_shared_with_forked_processes(self):
        shm = SharedMemory(1 << 20)

        def run(function):
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', DeprecationWarning)  # multi-threaded process
                pid = os.fork()
            if not pid:
                os._exit(0 if function() else 1)
            _pid, status = os.waitpid(pid, 0)
            return os.waitstatus_to_exitcode(status)

        k = key('child')
        self.assertEqual(run(lambda: shm.set__(k, b'from child') or True), 0)
        self.assertEqual(run(lambda: shm.get(k) == b'from child'), 0)
        self.assertEqual(shm.get(k), b'from child')

    def test_report(self):
        shm = SharedMemory(1 << 20)
        shm.set__(key('a'), b'value a')
        self.assertEqual(shm.report(), "819 slots, ring 0/0 MB")

    def test_unknown_cache(self):
        with self.assertRaises(ValueError):
            ormcache('x', cache='unknown', shared=True)


class TestSharedQwebCode(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.view = cls.env['ir.ui.view'].create({
            'name': 'test shared code',
            'type': 'qweb',
            'arch': '<t t-name="test_shared_code"><div t-out="name"/></t>',
        })

    def setUp(self):
        super().setUp()
        self.shm = SharedMemory(4 << 20)
        self.startPatcher(patch('odoo.orm.cache.get_shared_memory', lambda: {'templates': self.shm}))
        # as if the creation of the view was committed: the cache of the worker
        # is not invalidated by the transaction
        cache, _key, _counter = get_cache_key_counter(self.env['ir.qweb']._generate_code_cached, self.view.id)
        while hasattr(cache, 'parent'):
            if cache.parent is None:
                self.patch(cache, 'parent', LRU(1024))
            cache = cache.parent
        self.wrote = False
        self.cold_worker()
        self.compiled = []
        generate_code = type(self.env['ir.qweb'])._generate_code

        def counting_generate_code(qweb, template):
            self.compiled.append(template)
            return generate_code(qweb, template)

        self.patch(type(self.env['ir.qweb']), '_generate_code', counting_generate_code)

    def cold_worker(self):
        """ Forget the code like a new worker: empty the worker's caches,
        without invalidating them. """
        cache, _key, _counter = get_cache_key_counter(self.env['ir.qweb']._generate_code_cached, self.view.id)
        while hasattr(cache, 'parent'):
            cache.data.clear()
            cache = cache.parent
        cache.clear()

    def render(self):
        # as a transaction that did not write (unless self.wrote)
        with patch.object(self.env.transaction, '_wrote__', self.wrote):
            return str(self.env['ir.qweb']._render(self.view.id, {'name': 'World'}))

    def signal(self):
        """ Another state of the database: the 'templates' cache was invalidated
        by another worker. """
        registry_caches = dict(self.env.transaction._registry_caches__)
        seq, data = registry_caches['templates']
        registry_caches['templates'] = (seq + 1, data)
        self.patch(self.env.transaction, '_registry_caches__', registry_caches)

    def test_cold_worker_reuses_shared_code(self):
        self.assertEqual(self.render(), '<div>World</div>')
        self.assertEqual(self.compiled, [self.view.id])
        self.cold_worker()
        self.assertEqual(self.render(), '<div>World</div>')
        self.assertEqual(self.compiled, [self.view.id], "the code comes from the shared memory")

    def test_not_shared_after_invalidation(self):
        self.render()
        self.env.transaction.invalidate_ormcache('templates')
        self.view.arch = '<t t-name="test_shared_code"><span t-out="name"/></t>'
        self.assertEqual(self.render(), '<span>World</span>')
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_other_database(self):
        """ Same template id and same signaling sequences in another database:
        the shared entry of a database is never used by another one. """
        self.render()
        self.cold_worker()
        self.patch(self.env.registry, 'db_name', 'other_database')
        self.render()
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_not_shared_when_wrote(self):
        self.wrote = True
        self.render()
        self.cold_worker()
        self.render()
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_signaling_changes_the_key(self):
        self.render()
        self.cold_worker()
        self.signal()
        self.render()
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_no_shared_memory(self):
        with patch('odoo.orm.cache.get_shared_memory', lambda: None):
            self.render()
            self.cold_worker()
            self.render()
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_cache_not_shared(self):
        """ The shared memory has no table for the cache (size 0). """
        shm = {'stable': SharedMemory(1 << 20)}
        with patch('odoo.orm.cache.get_shared_memory', lambda: shm):
            self.assertEqual(self.render(), '<div>World</div>')
            self.cold_worker()
            self.render()
        self.assertEqual(self.compiled, [self.view.id, self.view.id])

    def test_registry_lru(self):
        """ A small LRU per registry in front of the shared memory. """
        with patch('odoo.orm.registry.get_shared_memory', lambda: {'templates': self.shm}):
            self.assertEqual(registry_cache_size('templates'), SHARED_LRU_SIZE)
            self.assertEqual(registry_cache_size('stable'), _REGISTRY_CACHES['stable'])

    def test_values_of_a_writing_transaction(self):
        """ They stay in the transaction (like CacheLayer), not in the shared memory. """
        self.wrote = True
        self.render()
        self.assertFalse(self.wrote_shared())
        self.render()
        self.assertEqual(self.compiled, [self.view.id], "kept for the transaction")

    def test_loaded_once_per_code_object(self):
        qweb = self.env['ir.qweb']
        code = qweb._compile_code(self.view.id)
        self.assertIs(qweb._IrQweb__load_code(code, 'x')[0], qweb._IrQweb__load_code(code, 'x')[0])
        copy = marshal.loads(marshal.dumps(code))
        self.assertIsNot(qweb._IrQweb__load_code(copy, 'x')[0], qweb._IrQweb__load_code(code, 'x')[0])
        key = id(copy[4])
        self.assertIn(key, ir_qweb._LOADED_CODE)
        del copy
        self.assertNotIn(key, ir_qweb._LOADED_CODE, "forgotten with the code object")

    def test_not_found_template_is_marshallable(self):
        qweb = self.env['ir.qweb']
        code = qweb._compile_code(-1)
        self.assertIsNone(code[4])
        functions, def_name, _options, _code = qweb._IrQweb__load_code(marshal.loads(marshal.dumps(code)), -1)
        with self.assertRaises(Exception) as shared:
            functions[def_name](qweb, {}, {}, None)
        with self.assertRaises(Exception) as local:
            qweb._IrQweb__load_code(code, -1)[0][def_name](qweb, {}, {}, None)
        self.assertIs(type(shared.exception), type(local.exception))
        self.assertNotEqual(type(shared.exception), Exception)

    def test_render_without_registry(self):
        """ The rendering outside a registry does not use the shared memory. """
        def loader(template_name):
            return etree.fromstring('<p t-out="name"/>'), template_name
        self.assertEqual(str(ir_qweb.render('abc', {'name': 'World'}, loader)), '<p>World</p>')
        self.assertFalse(self.wrote_shared())

    def wrote_shared(self):
        return HEADER.unpack_from(self.shm.buffer, 0)[0] != 1  # the position of the ring

    def test_error_class_by_name(self):
        """ The class of an error is one of the known exceptions, never a name
        resolved from the data (which a process may have written). """
        qweb = self.env['ir.qweb']
        for name in ('posix:system', 'system', 'Exception', 'ConcurrencyError'):
            code = ('', {}, 'not_found_template', (name, 'echo', ''), None)
            functions, def_name, _options, _code = qweb._IrQweb__load_code(code, 'x')
            with self.assertRaises(ValueError):
                functions[def_name](qweb, {}, {}, None)
        code = ('', {}, 'not_found_template', ('MissingError', 'missing', ''), None)
        functions, def_name, _options, _code = qweb._IrQweb__load_code(code, 'x')
        with self.assertRaises(MissingError):
            functions[def_name](qweb, {}, {}, None)

    def test_server_action_cannot_load_code(self):
        action_values = {'name': 'load', 'model_id': self.env.ref('base.model_res_partner').id, 'state': 'code'}
        with self.assertRaises((NameError, ValidationError)):
            self.env['ir.actions.server'].create({
                **action_values, 'code': "env['ir.qweb']._IrQweb__load_code(('', {}, 'x', None, None), 'x')",
            })
        action = self.env['ir.actions.server'].create({
            **action_values, 'code': "env['ir.qweb']._load_code(('', {}, 'x', ('ValueError', 'm', ''), None), 'x')",
        })
        with self.assertRaises(ValueError):  # AttributeError in safe_eval
            action.run()

    def test_not_shareable(self):
        """ Unmarshallable value or unstable key: the method is no longer shared. """
        qweb = self.env['ir.qweb']
        self.patch(self.env.transaction, '_wrote__', False)

        def method(self, arg):
            return Markup(arg)
        cache = ormcache('arg', cache='templates', shared=True)
        cache(method)
        with self.assertLogs('odoo.orm.cache', 'WARNING') as logs:
            self.assertEqual(cache.lookup(qweb, 'a'), Markup('a'))
        self.assertIn("a value can not be shared", logs.output[0])
        self.assertFalse(cache.shared)

        cache = ormcache('arg', cache='templates', shared=True)
        cache(lambda self, arg: 1)
        with self.assertLogs('odoo.orm.cache', 'WARNING') as logs:
            self.assertEqual(cache.lookup(qweb, object()), 1)
        self.assertIn("a key can not be shared", logs.output[0])
        self.assertFalse(cache.shared)
