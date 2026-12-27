# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import defaultdict

from odoo import http
from odoo.http.routing_map import Controller, _generate_routing_rules
from odoo.tests import BaseCase, tagged
from odoo.tests.common import Like

from .test_common import TestHttpBase


def _readonly(controller, rule, args):
    return True


class TestReplicaRouting(BaseCase):
    """Read/write mode resolved when building the routing map."""

    def setUp(self):
        super().setUp()
        # controllers defined in the tests must not leak in the real routing map
        self.patch(Controller, 'children_classes', defaultdict(list))

    def get_replica(self, url):
        rules = {
            url: endpoint.routing
            for url, endpoint in _generate_routing_rules(['test_http'], nodb_only=False)
        }
        return rules[url]['replica']

    def test_default_from_methods(self):
        class Ctrl(http.Controller):
            @http.route('/any', auth='public')
            def any(self):
                pass

            @http.route('/get', auth='public', methods=['GET'])
            def get(self):
                pass

            @http.route('/safe', auth='public', methods=['GET', 'HEAD', 'OPTIONS', 'TRACE'])
            def safe(self):
                pass

            @http.route('/get-post', auth='public', methods=['GET', 'POST'])
            def get_post(self):
                pass

            @http.route('/post', auth='public', methods=['POST'])
            def post(self):
                pass

            @http.route('/json2-get', type='json2', auth='user', methods=['GET'])
            def json2_get(self):
                pass

        with self.assertNoLogs('odoo.http', 'WARNING'):
            self.assertIs(self.get_replica('/any'), False)
            self.assertIs(self.get_replica('/get'), True)
            self.assertIs(self.get_replica('/safe'), True)
            self.assertIs(self.get_replica('/get-post'), False)
            self.assertIs(self.get_replica('/post'), False)
            self.assertIs(self.get_replica('/json2-get'), True)

    def test_default_auth_none(self):
        class Ctrl(http.Controller):
            @http.route('/none', auth='none')
            def none(self):
                pass

            @http.route('/none-get', auth='none', methods=['GET'])
            def none_get(self):
                pass

            @http.route('/none-post', auth='none', methods=['POST'])
            def none_post(self):
                pass

        self.assertIs(self.get_replica('/none'), True)
        self.assertIs(self.get_replica('/none-get'), True)
        self.assertIs(self.get_replica('/none-post'), True)

    def test_explicit(self):
        class Ctrl(http.Controller):
            @http.route('/true', auth='public', methods=['POST'], replica=True)
            def true(self):
                pass

            @http.route('/false', auth='public', methods=['GET'], replica=False)
            def false(self):
                pass

            @http.route('/callable', auth='public', replica=_readonly)
            def func(self):
                pass

        self.assertIs(self.get_replica('/true'), True)
        self.assertIs(self.get_replica('/false'), False)
        self.assertIs(self.get_replica('/callable'), _readonly)

    def test_override_methods(self):
        class Parent(http.Controller):
            @http.route('/get', auth='public', methods=['GET'])
            def get(self):
                pass

        class Child(Parent):
            @http.route(methods=['GET', 'POST'])
            def get(self):
                pass

        self.assertIs(self.get_replica('/get'), False)

    def test_override_sets_replica(self):
        class Parent(http.Controller):
            @http.route('/any', auth='public')
            def any(self):
                pass

            @http.route('/get', auth='public', methods=['GET'])
            def get(self):
                pass

        class Child(Parent):
            @http.route(replica=True)
            def any(self):
                pass

            @http.route(replica=False)
            def get(self):
                pass

        with self.assertNoLogs('odoo.http', 'WARNING'):
            self.assertIs(self.get_replica('/any'), True)
            self.assertIs(self.get_replica('/get'), False)

    def test_override_conflict(self):
        class Parent(http.Controller):
            @http.route('/true', auth='public', replica=True)
            def true(self):
                pass

            @http.route('/false', auth='public', methods=['GET'], replica=False)
            def false(self):
                pass

        class Child(Parent):
            @http.route(replica=False)
            def true(self):
                pass

            @http.route(replica=True)
            def false(self):
                pass

        with self.assertLogs('odoo.http', 'WARNING') as capture:
            rules = {
                url: endpoint.routing
                for url, endpoint in _generate_routing_rules(['test_http'], nodb_only=False)
            }
        self.assertIs(rules['/true']['replica'], False)
        self.assertIs(rules['/false']['replica'], False)
        self.assertEqual(capture.output, [  # methods are visited in alphabetical order
            Like("...Child.false made the route replica altough its parent was defined as read/write..."),
            Like("...Child.true made the route read/write altough its parent was defined as replica..."),
        ])


@tagged('post_install', '-at_install')
class TestReplicaDispatch(TestHttpBase):
    """Cursor actually used when serving the requests."""

    def assertCursorMode(self, url, mode, method='GET'):
        res = self.url_open(url, method=method)
        res.raise_for_status()
        self.assertEqual(res.text, mode, f"{method} {url}")

    def test_default(self):
        self.assertCursorMode('/test_http/replica/get', 'ro')
        self.assertCursorMode('/test_http/replica/get-post', 'rw')
        self.assertCursorMode('/test_http/replica/get-post', 'rw', method='POST')
        self.assertCursorMode('/test_http/replica/any', 'rw')
        self.assertCursorMode('/test_http/replica/any', 'rw', method='POST')
        self.assertCursorMode('/test_http/replica/none', 'ro')
        self.assertCursorMode('/test_http/replica/none', 'ro', method='POST')

    def test_explicit(self):
        self.assertCursorMode('/test_http/replica/true', 'ro')
        self.assertCursorMode('/test_http/replica/true', 'ro', method='POST')
        self.assertCursorMode('/test_http/replica/false', 'rw')
