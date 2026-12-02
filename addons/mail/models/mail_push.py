# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from requests import Session

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.addons.mail.tools.web_push import push_to_end_point, DeviceUnreachableError

_logger = logging.getLogger(__name__)


class MailPush(models.Model):
    _name = 'mail.push'
    _description = "Push Notification"

    mail_push_device_id = fields.Many2one('mail.push.device', string='devices', required=True, ondelete="cascade")
    payload = fields.Text()

    @api.model
    def _push_notification_to_endpoint(self, batch_size=50):
        """Send to web browser endpoint computed notification"""
        api.process.run_cron(self.sudo(), '_send_push', batch_size=batch_size)

    _send_push_cron_id = 'mail.ir_cron_web_push_notification'
    _send_push_batch_size = 50

    def _send_push_precondition(self):
        ir_parameter_sudo = self.env['ir.config_parameter'].sudo()
        if not ir_parameter_sudo.get_str('mail.web_push_vapid_private_key') or not ir_parameter_sudo.get_str('mail.web_push_vapid_public_key'):
            return Domain.FALSE
        # the payload is always set, this matches all the notifications
        return Domain('payload', '!=', False)

    def _send_push_error_handler(self, exception):
        raise exception

    def _send_push(self):
        ir_parameter_sudo = self.env['ir.config_parameter'].sudo()
        vapid_private_key = ir_parameter_sudo.get_str('mail.web_push_vapid_private_key')
        vapid_public_key = ir_parameter_sudo.get_str('mail.web_push_vapid_public_key')

        session = api.process.resource(self, '_send_push', key='session')
        if session is None:
            session = api.process.resource(self, '_send_push', key='session', set_resource=Session())
        devices_to_unlink = set()

        # process send notif
        devices = self.mail_push_device_id.grouped('id')
        for web_push_notification_sudo in self:
            device = devices.get(web_push_notification_sudo.mail_push_device_id.id)
            if device.id in devices_to_unlink:
                continue
            try:
                push_to_end_point(
                    base_url=self.get_base_url(),
                    device={
                        'id': device.id,
                        'endpoint': device.endpoint,
                        'keys': device.keys
                    },
                    payload=web_push_notification_sudo.payload,
                    vapid_private_key=vapid_private_key,
                    vapid_public_key=vapid_public_key,
                    session=session,
                )
            except DeviceUnreachableError:
                devices_to_unlink.add(device.id)
            except Exception as e:  # noqa: BLE001
                # Avoid blocking the whole cron just for a notification exception
                _logger.error('An error occurred while trying to send web push: %s', e)

        # clean up notif
        self.unlink()

        # clean up obsolete devices
        if devices_to_unlink:
            self.env['mail.push.device'].sudo().browse(devices_to_unlink).unlink()
