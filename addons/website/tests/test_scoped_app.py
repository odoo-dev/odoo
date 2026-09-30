# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json
import re

from odoo.tests import HttpCase, tagged


@tagged('-at_install', 'post_install')
class TestScopedApp(HttpCase):
    """ The PWA install page serves frontend assets, so it has to expose a
    frontend session. `website` extends `get_frontend_session_info` with
    `request.website`, which is only set on a `website=True` route, hence the
    `/scoped_app` override in `http_routing`.
    """

    def test_scoped_app_exposes_the_session(self):
        """ Frontend services read the session while starting (mail's
        `discuss.upgrade` needs `server_version_info`); without it they throw
        and no public component is ever mounted.
        """
        # a missing `request.website` raises while rendering the page
        response = self.url_open('/scoped_app?app_id=base&path=odoo')
        response.raise_for_status()

        match = re.search(r'odoo\.__session_info__\s*=\s*(.*);\s*$', response.text, re.M)
        self.assertTrue(match, "the install page must expose the frontend session")
        self.assertIn('server_version_info', json.loads(match.group(1)))

    def test_scoped_app_mounts_the_install_component(self):
        """ What the user sees: the install page must not stay blank. """
        self.browser_js(
            '/scoped_app?app_id=base&path=odoo',
            "console.log('test successful')",
            "document.querySelector('.o_install_scoped_app')",
            login='admin',
        )
