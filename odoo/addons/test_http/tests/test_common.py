# Part of Odoo. See LICENSE file for full copyright and licensing details.

import dataclasses
import re
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Literal
from unittest.mock import patch

from werkzeug.datastructures import ResponseCacheControl
from werkzeug.http import parse_cache_control_header

import odoo.http.geoip
from odoo.http.router import root
from odoo.tools import config, reset_cached_properties
from odoo.tools.misc import submap

from odoo.addons.base.tests.common import HttpCaseWithUserDemo
from odoo.addons.test_http.utils import MemoryGeoipResolver

ANSI_COLOR_RE = ansi_escape_8bit = re.compile(
    r'(?:\x1B[@-Z\\-_]|[\x80-\x9A\x9C-\x9F]|(?:\x1B\[|\x9B)[0-?]*[ -/]*[@-~])')

HTTP_DATETIME_FORMAT = '%a, %d %b %Y %H:%M:%S GMT'
HTTP_SERVER_LOG_RE = re.compile(r'''^
(?:(?P<loglevel>DEBUG|INFO|WARNING|ERROR|CRITICAL):odoo\.http\.server:)?
(?:\[(?P<type>\w+)\]\ )?
(?P<remote_addr>[0-9A-Fa-f:.]+?)  # ipv4/ipv6
\ (?P<ident>-|[BS]/[\w/+=-]+?)  # [BS]/<base64>
\ (?P<http_auth>-|[\w/+=-]+)  # base64
\ \[(?P<date>[\w:/ ]+)\]  # 07/Aug/2026 06:03:51
\ "(?P<method>[-!#$%&'*+.^_`|a-zA-Z0-9]+)  # rfc9110 token
\ (?P<target>\S+)
\ (?P<http_version>HTTP/(?:\?|1\.[01]))"
\ (?P<http_response_status>-|[1-5][0-9][0-9])
\ (?P<http_response_body>-|[0-9]+|stream)
\ (?P<query_count>[0-9]+)
\ (?P<query_time>[0-9]+\.[0-9]+)
\ (?P<remaining_time>[0-9]+\.[0-9]+)
\ (?P<cursor_mode>-|ro|rw|ro->rw)
$''', re.X)


@dataclasses.dataclass
class HttpLogLine:  # ruff: ignore[eq-without-hash]
    loglevel: str | None
    type: str
    remote_addr: str
    ident: str
    http_auth: str
    date: datetime
    method: str
    target: str
    http_version: str
    http_response_status: HTTPStatus | Literal['-']
    http_response_body: int | Literal['stream', '-']
    query_count: int
    query_time: float
    remaining_time: float
    cursor_mode: str


class TestHttpBase(HttpCaseWithUserDemo):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        geoip_resolver = MemoryGeoipResolver()

        reset_cached_properties(root)
        cls.addClassCleanup(reset_cached_properties, root)
        cls.classPatch(config, 'options', config.options.new_child({
            'server_wide_modules': ['base', 'web', 'rpc', 'test_http'],
        }))
        cls.classPatch(odoo.http.geoip, '_geoip_city_db', lambda: geoip_resolver)
        cls.classPatch(odoo.http.geoip, '_geoip_country_db', lambda: geoip_resolver)

    def db_url_open(self, url, *args, allow_redirects=False, **kwargs):
        return self.url_open(url, *args, allow_redirects=allow_redirects, **kwargs)

    def nodb_url_open(self, url, *args, allow_redirects=False, **kwargs):
        with patch('odoo.http.router.db_list') as db_list, \
             patch('odoo.http.router.db_filter') as db_filter:
            db_list.return_value = []
            db_filter.return_value = []
            return self.url_open(url, *args, allow_redirects=allow_redirects, **kwargs)

    def multidb_url_open(self, url, *args, allow_redirects=False, dblist=(), **kwargs):
        dblist = dblist or self.db_list
        assert len(dblist) >= 2, "There should be at least 2 databases"
        with patch('odoo.http.router.db_list') as db_list, \
             patch('odoo.http.router.db_filter') as db_filter, \
             patch('odoo.http.router.Registry') as Registry:
            db_list.return_value = dblist
            db_filter.side_effect = lambda dbs, host=None: [db for db in dbs if db in dblist]
            Registry.return_value = self.registry
            return self.url_open(url, *args, allow_redirects=allow_redirects, **kwargs)

    def parse_http_cache_control(self, cache_control):
        return parse_cache_control_header(cache_control, None, ResponseCacheControl)

    def assertCacheControl(self, response, cache_control):
        self.assertEqual(
           self.parse_http_cache_control(response.headers['Cache-Control']),
           self.parse_http_cache_control(cache_control),
        )

    def parse_http_expires(self, expires):
        return datetime.strptime(expires, HTTP_DATETIME_FORMAT).replace(tzinfo=UTC)

    def parse_http_logline(self, logline):
        logline = ANSI_COLOR_RE.sub('', logline)  # strip colors
        match = HTTP_SERVER_LOG_RE.fullmatch(logline)
        if not match:
            return None

        groups = match.groupdict()
        for key in (
            'ident', 'http_auth', 'http_response_status', 'http_response_body',
            'cursor_mode',
        ):
            if groups[key] == '-':
                groups[key] = None
        if groups['http_response_status']:
            groups['http_response_status'] = HTTPStatus(int(groups['http_response_status']))
        if groups['http_response_body']:
            groups['http_response_body'] = int(groups['http_response_body'])
        groups['query_count'] = int(groups['query_count'])
        groups['query_time'] = float(groups['query_time'])
        groups['remaining_time'] = float(groups['remaining_time'])
        return HttpLogLine(**groups)

    def assertHttpLogsEqual(self, capture, truths):
        self.assertEqual(len(capture.output), len(truths), (capture.output, truths))
        for no, (logline, truth) in enumerate(zip(capture.output, truths), start=1):
            msg = f"element #{no} is different\n{logline}"
            log = self.parse_http_logline(logline)
            if truth is None:
                self.assertIsNone(log, msg)
            else:
                self.assertIsNotNone(log, msg)
                self.assertEqual(submap(vars(log), truth), truth, msg)
