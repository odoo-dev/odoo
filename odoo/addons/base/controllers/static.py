# Part of Odoo. See LICENSE file for full copyright and licensing details.

from werkzeug.exceptions import NotFound

from odoo.http import Controller, Response, request, route
from odoo.http.stream import STATIC_CACHE, Stream


class StaticController(Controller):
    @route('/<static_file:filepath>', type='http', auth='nodb', methods=['GET', 'HEAD'], save_session=False)
    def serve_static(self, filepath: str) -> Response:
        """ Serve a static file from the file system. """
        debug = (
            'assets' in request.session.debug and
            ' wkhtmltopdf ' not in request.httprequest.user_agent.string
        )
        try:
            return Stream.from_path(filepath, public=True).get_response(
                max_age=0 if debug else STATIC_CACHE,
                content_security_policy=None,
            )
        except OSError:  # cover both missing file and invalid permissions
            raise NotFound(f'File "{request.httprequest.path}" not found.\n')
