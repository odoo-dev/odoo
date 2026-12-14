import logging

from odoo import models, modules, tools
from odoo.addons.account_edi_proxy_client.models.account_edi_proxy_user import AccountEdiProxyError
from odoo.addons.account_peppol.models.account_edi_proxy_user import BATCH_SIZE

_logger = logging.getLogger(__name__)


class AccountEdiProxyClientUser(models.Model):
    _inherit = 'account_edi_proxy_client.user'

    def _cron_l10n_ae_peppol_get_new_tax_data_documents(self):
        edi_users = self.search([
            ('company_id.account_peppol_proxy_state', 'in', ('sender', 'smp_registration', 'receiver')),
            ('company_id.peppol_eas', '=', '0235'),
            ('proxy_type', 'in', self._get_peppol_proxy_types()),
        ])
        edi_users._l10n_ae_peppol_get_new_tax_data_documents()

    def _l10n_ae_peppol_get_new_tax_data_documents(self):
        need_retrigger = False
        for edi_user in self:
            company = edi_user.company_id
            edi_user = edi_user.with_company(company)

            # Only look for the TDDs of moves still waiting for one: a TDD is never acknowledged before being attached.
            moves_waiting_for_tdd = self.env['account.move']._l10n_ae_get_moves_waiting_for_tdd(company)
            if not moves_waiting_for_tdd:
                continue
            try:
                messages = edi_user._call_peppol_proxy(
                    endpoint=edi_user._get_peppol_proxy_endpoint('1/get_ae_tax_data_documents'),
                    params={
                        'uuids': moves_waiting_for_tdd.mapped('peppol_message_uuid'),
                        'limit': self.env.context.get('peppol_crons_job_count') or BATCH_SIZE,
                    },
                )
                message_uuids = [message['uuid'] for message in messages.get('messages', [])]
                tdd_messages = message_uuids and edi_user._call_peppol_proxy(
                    endpoint=edi_user._get_peppol_proxy_endpoint('1/get_document'),
                    params={'message_uuids': message_uuids},
                )
            except AccountEdiProxyError as e:
                _logger.error('Error while receiving the UAE tax data documents from Peppol Proxy: %s', e.message)
                continue
            if not tdd_messages:
                continue
            need_retrigger = need_retrigger or messages.get('has_more', False)

            processed_uuids = edi_user._l10n_ae_peppol_process_new_tax_data_messages(moves_waiting_for_tdd, tdd_messages)
            if not (modules.module.current_test or tools.config['test_enable']):
                # Commit the attachments before acknowledging the TDDs: once acked, the proxy no longer lists them.
                self.env.cr.commit()
            try:
                edi_user._peppol_ack_messages(processed_uuids)
            except AccountEdiProxyError as e:
                # Not acked: the TDDs are listed again and skipped, as their move already has its TDD attachment
                _logger.error('Error while acknowledging the UAE tax data documents on Peppol Proxy: %s', e.message)

        if need_retrigger:
            self.env.ref('l10n_ae_peppol.ir_cron_l10n_ae_peppol_get_new_tax_data_documents')._trigger()

    def _l10n_ae_peppol_process_new_tax_data_messages(self, moves, messages):
        """Attach the fetched TDDs to their source move.

        :returns: the uuids of the TDDs that were attached.
        """
        moves_by_uuid = moves.grouped('peppol_message_uuid')
        processed_uuids = []
        for uuid, content in messages.items():
            move = moves_by_uuid.get(content.get('source_uuid'))
            if not move or content.get('error') or not content.get('document'):
                continue
            attachment = self._create_peppol_attachment(content)
            attachment.write({
                'name': f"{content['document_type']}_{attachment.name}",
                'res_model': 'account.move',
                'res_id': move.id,
            })
            # The TDD is not an invoice to import on the move
            move.with_context(disable_attachment_import=True).message_post(
                body=self.env._("Tax Data Document (TDD) fetched."),
                attachment_ids=attachment.ids,
                message_type='comment',
                subtype_xmlid='mail.mt_note',
            )
            move.l10n_ae_tdd_attachment_id = attachment
            processed_uuids.append(uuid)
        return processed_uuids
