from base64 import b64encode
from unittest.mock import patch

from odoo.tests.common import tagged
from odoo.tools.misc import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestL10nAePeppolTaxDataDocuments(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ae')
    def setUpClass(cls):
        super().setUpClass()
        cls.company_data['company'].write({
            'peppol_eas': '0235',
            'peppol_endpoint': '1234567897',
            'account_peppol_proxy_state': 'receiver',
        })
        private_key = cls.env['certificate.key'].create({
            'name': 'Test key PEPPOL',
            'content': b64encode(file_open('account_peppol/tests/assets/private_key.pem', 'rb').read()),
        })
        cls.proxy_user = cls.env['account_edi_proxy_client.user'].create({
            'id_client': 'ae-client',
            'proxy_type': 'peppol',
            'edi_mode': 'test',
            'edi_identification': '0235:1234567897',
            'company_id': cls.company_data['company'].id,
            'private_key_id': private_key.id,
        })
        cls.move = cls.init_invoice('out_invoice', amounts=[100.0], post=True)
        cls.move.peppol_message_uuid = 'U1'

    def _fetch_tax_data_documents(self, tdd_messages):
        calls = []

        def _call_peppol_proxy(edi_user, endpoint, params=None):
            calls.append((endpoint, params))
            return {
                '/api/peppol/1/get_ae_tax_data_documents': {'messages': [{'uuid': uuid} for uuid in tdd_messages], 'has_more': False},
                '/api/peppol/1/get_document': tdd_messages,
                '/api/peppol/1/ack': {},
            }[endpoint]

        ProxyUser = self.env.registry['account_edi_proxy_client.user']
        with (
            patch.object(ProxyUser, '_call_peppol_proxy', _call_peppol_proxy),
            patch.object(ProxyUser, '_peppol_get_decoded_document', return_value=b'<TaxData/>'),
        ):
            self.proxy_user._l10n_ae_peppol_get_new_tax_data_documents()
        return calls

    def test_fetch_tax_data_documents(self):
        calls = self._fetch_tax_data_documents({
            'T1': {'source_uuid': 'U1', 'document_type': 'TaxData', 'filename': 'INV_1', 'document': 'x', 'enc_key': 'x', 'state': 'done'},
            'T2': {'source_uuid': 'unknown', 'document_type': 'TaxData', 'filename': 'INV_2', 'document': 'x', 'enc_key': 'x', 'state': 'done'},
        })
        self.assertEqual(calls[0][1]['uuids'], ['U1'])
        self.assertEqual(calls[-1], ('/api/peppol/1/ack', {'message_uuids': ['T1']}))
        self.assertRecordValues(self.move.l10n_ae_tdd_attachment_id, [{
            'res_model': 'account.move',
            'res_id': self.move.id,
            'raw': b'<TaxData/>',
        }])
        self.assertTrue(self.move.l10n_ae_tdd_attachment_id.name.startswith('TaxData_'))
