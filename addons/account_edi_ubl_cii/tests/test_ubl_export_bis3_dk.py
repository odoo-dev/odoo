from lxml import etree

from odoo.addons.account_edi_ubl_cii.tests.common import TestUblBis3Common
from odoo.tests import tagged


@tagged('post_install_l10n', 'post_install', '-at_install', *TestUblBis3Common.extra_tags)
class TestUblExportBis3DK(TestUblBis3Common):

    @classmethod
    def _create_company(cls, **create_values):
        company = super()._create_company(**create_values)
        company.partner_id.write({
            'street': "Nørregade 1",
            'zip': "1165",
            'city': "København",
            'vat': 'DK12345674',
            'company_registry': '12345674',
            'country_id': cls.env.ref('base.dk').id,
            'peppol_eas': '0184',
            'peppol_endpoint': '12345674',
        })
        return company

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_dk = cls.env['res.partner'].create({
            **cls._create_partner_default_values(),
            'name': 'partner_dk',
            'street': "Vesterbrogade 1",
            'zip': "1620",
            'city': "København",
            'vat': 'DK88146328',
            'company_registry': '88146328',
            'country_id': cls.env.ref('base.dk').id,
            'peppol_eas': '0088',  # GLN
            'peppol_endpoint': '5790000000005',
        })
        cls.company_bank = cls.env['res.partner.bank'].create({
            'partner_id': cls.env.company.partner_id.id,
            'acc_number': 'DK8250514116589944',
            'allow_out_payment': True,
        })
        cls.invoice = cls._create_invoice_one_line(product_id=cls.product_a, partner_id=cls.partner_dk, post=True)

    def _export_party_legal_entity_company_id(self, invoice, party):
        xml, errors = self.env['account.edi.xml.ubl_bis3']._export_invoice(invoice)
        node = etree.fromstring(xml).find(
            f'.//{{*}}{party}/{{*}}Party/{{*}}PartyLegalEntity/{{*}}CompanyID'
        )
        return node, errors

    def _export_payment_means(self, invoice):
        xml, errors = self.env['account.edi.xml.ubl_bis3']._export_invoice(invoice)
        nodes = etree.fromstring(xml).findall('./{*}PaymentMeans')
        return nodes, errors

    def test_export_party_legal_entity_cvr(self):
        """ DK-R-014 / DK-R-017: PartyLegalEntity/CompanyID must be the CVR number with schemeID 0184,
        even when the Peppol endpoint of the partner is not a CVR number (e.g. GLN). """
        for party, cvr in (('AccountingSupplierParty', '12345674'), ('AccountingCustomerParty', '88146328')):
            node, errors = self._export_party_legal_entity_company_id(self.invoice, party)
            self.assertFalse(errors)
            self.assertEqual(node.text, cvr)
            self.assertEqual(node.get('schemeID'), '0184')

    def test_export_party_legal_entity_cvr_missing(self):
        """ The export fails when a Danish party has no Company ID (CVR number). """
        self.partner_dk.company_registry = False

        _node, errors = self._export_party_legal_entity_company_id(self.invoice, 'AccountingCustomerParty')
        self.assertIn("partner_dk should have a CVR number in the Company ID field.", errors)

    def test_export_payment_means_valid_dk_bank_account(self):
        """ The export should contain bank account data in payment means (see DK-R-005 & DK-R-006)"""
        nodes, errors = self._export_payment_means(self.invoice)
        self.assertFalse(errors)
        self.assertEqual(len(nodes), 1)
        expected_payment_means = """
        <cac:PaymentMeans
            xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
            xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
            <cbc:PaymentMeansCode name="Payment to bank account">42</cbc:PaymentMeansCode>
            <cbc:PaymentID>___ignore___</cbc:PaymentID>
            <cac:PayeeFinancialAccount>
                <cbc:ID>4116589944</cbc:ID>
                <cac:FinancialInstitutionBranch>
                    <cbc:ID>5051</cbc:ID>
                </cac:FinancialInstitutionBranch>
            </cac:PayeeFinancialAccount>
        </cac:PaymentMeans>
        """
        self.assertXmlTreeEqual(nodes[0], self.get_xml_tree_from_string(expected_payment_means))

        # Now test without bank account
        self.company_bank.unlink()
        self.invoice.button_draft()
        self.invoice.partner_bank_id = False
        self.invoice.action_post()
        nodes, errors = self._export_payment_means(self.invoice)
        self.assertFalse(errors)
        self.assertEqual(len(nodes), 1)
        expected_payment_means = """
        <cac:PaymentMeans
            xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
            xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
            <cbc:PaymentMeansCode name="unknown">1</cbc:PaymentMeansCode>
            <cbc:PaymentID>___ignore___</cbc:PaymentID>
        </cac:PaymentMeans>
        """
        self.assertXmlTreeEqual(nodes[0], self.get_xml_tree_from_string(expected_payment_means))
