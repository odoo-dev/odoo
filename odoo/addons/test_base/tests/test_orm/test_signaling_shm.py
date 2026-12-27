# Part of Odoo. See LICENSE file for full copyright and licensing details.
import os
import time
from unittest.mock import patch

from odoo.orm import signaling
from odoo.tests.common import BaseCase


def seq(*values):
    """ Sequences of a slot: the given ones, then zeros. """
    return (*values, *[0] * (len(signaling.NAMES) - len(values)))


def slot_handle(index, oid=42):
    handle = signaling.RegistryHandle(oid)
    handle.index = index
    return handle


def announce(region, index, oid, announced):
    region.update_if(index, oid, lambda data: {'announced': max(data.announced, announced)})


class TestSignalingRegion(BaseCase):
    """ Unit tests of the shared memory region, without listener. """

    def setUp(self):
        super().setUp()
        self.region = signaling.Region(slots=16)
        self.addCleanup(os.close, self.region.fd)
        self.startPatcher(patch.object(signaling, '_region', self.region))
        self.region.heartbeat()

    def test_request(self):
        index = self.region.request(42)
        self.assertGreaterEqual(index, 0)
        self.assertEqual(self.region.request(42), index)
        self.assertNotEqual(self.region.request(43), index)
        self.assertEqual(self.region.request(0), -1)
        data = self.region.read(index)
        self.assertEqual(data.oid, 42)
        self.assertEqual(data.announced, signaling.UNKNOWN)
        self.assertEqual(data.version % 2, 0)
        self.assertEqual(self.region.find(42), index)
        self.region.update_if(index, 42, lambda data: {'oid': 0})
        self.assertEqual(self.region.find(42), -1)

    def test_full(self):
        for oid in range(1, 17):
            self.assertGreaterEqual(self.region.request(oid), 0)
        # the least recently updated slot is evicted
        for oid in range(1, 17):
            if oid != 5:
                self.region.update_sequences(self.region.find(oid), oid, seq(1, 1, 1))
        index = self.region.find(5)
        self.assertEqual(self.region.request(17), index)
        self.assertEqual(self.region.find(5), -1)
        self.assertEqual(self.region.read(index).announced, signaling.UNKNOWN)

    def test_check(self):
        index = self.region.request(42)
        slot = slot_handle(index)
        # never read under the table lock
        slot.update(seq(1, 1, None))
        self.assertIsNone(slot.sequences())
        self.region.update_sequences(index, 42, seq(1, 1, None), 2)
        self.assertEqual(self.region.read(index).announced, 2)
        self.assertEqual(slot.sequences(), seq(1, 1, 0))
        self.assertNotEqual(slot.sequences(), seq(1, 2, 0))

        # a writer announces a change: not trusted until the sequences are read
        announce(self.region, index, 42, 4)
        self.assertIsNone(slot.sequences())
        # a snapshot that does not see the commit
        slot.update(seq(1, 1, 0))
        self.assertIsNone(slot.sequences())
        # a snapshot that sees it
        slot.update(seq(1, 2, 1))
        self.assertEqual(slot.sequences(), seq(1, 2, 1))

        # values never go backwards
        slot.update(seq(1, 1, 0))
        data = self.region.read(index)
        self.assertEqual(data[len(signaling.SLOT_FIELDS):], seq(1, 2, 1))
        self.assertEqual(data.checked, 4)

    def test_check_gap(self):
        index = self.region.request(42)
        slot = slot_handle(index)
        self.region.update_sequences(index, 42, seq(1, 1, 1), 3)
        # a writer aborted after announcing (id 2 of 'default' is lost)
        announce(self.region, index, 42, 4)
        slot.update(seq(1, 1, 1))
        self.assertIsNone(slot.sequences())
        # read under the table lock: checked is the sum of the last values
        self.region.update_sequences(index, 42, seq(1, 1, 1), 4)
        self.assertEqual(slot.sequences(), seq(1, 1, 1))

    def test_check_expired(self):
        index = self.region.request(42)
        slot = slot_handle(index)
        self.region.update_sequences(index, 42, seq(1, 1, 1), 3)
        with self.region.lock():
            self.region.update(index, update_time=time.monotonic() - signaling.FRESH)
        self.assertIsNone(slot.sequences())

    def test_check_listener_dead(self):
        index = self.region.request(42)
        slot = slot_handle(index)
        self.region.update_sequences(index, 42, seq(1, 1, 1), 3)
        self.assertEqual(slot.sequences(), seq(1, 1, 1))
        signaling.HEADER.pack_into(self.region.buffer, 0, time.monotonic() - signaling.HEARTBEAT)
        self.assertFalse(self.region.listener_alive())
        self.assertIsNone(slot.sequences())

    def test_check_slot_reassigned(self):
        index = self.region.request(42)
        slot = slot_handle(index)
        self.region.update_if(index, 42, lambda data: {'oid': 0})
        self.assertEqual(self.region.request(43), index)  # takes the free slot
        self.region.update_sequences(index, 43, seq(1, 1, 1))
        slot.retry = time.monotonic() + 60
        self.assertIsNone(slot.sequences())


class TestSignalingListener(BaseCase):
    """ Unit tests of the listener callbacks, without database. """

    def setUp(self):
        super().setUp()
        self.region = signaling.Region(slots=4)
        self.addCleanup(os.close, self.region.fd)
        self.startPatcher(patch.object(signaling, '_region', self.region))
        self.listener = signaling.Listener(self.region)
        self.index = self.region.request(42)

    def test_notify(self):
        self.region.update_sequences(self.index, 42, seq(1, 1, 1), 3)
        self.region.heartbeat()
        slot = slot_handle(self.index)
        self.assertEqual(slot.sequences(), seq(1, 1, 1))
        self.listener.on_notify('42')
        self.assertIsNone(slot.sequences())
        # unknown database or invalid payload: ignored
        self.listener.on_notify('43')
        self.listener.on_notify('x')
        self.assertEqual(self.region.find(43), -1)
