# Part of Odoo. See LICENSE file for full copyright and licensing details.
from lxml import etree

from odoo.tests import tagged
from odoo.tests.common import BaseCase
from odoo.tools.misc import file_open

from odoo.addons.file_validator.validators import (
    ERROR,
    FATAL,
    UBLCenEn16931,
    validate_ubl_bis3,
)
from odoo.addons.file_validator.validators.ubl_common import UBL_NAMESPACES as NS


@tagged('post_install', '-at_install')
class TestUblBis3(BaseCase):
    """ The expected results are the ones of the official Schematrons (CEN-EN16931-UBL.sch 1.3.16 and
    PEPPOL-EN16931-UBL.sch 3.0.21) run by Saxon. The test files come from the IAP file_validator.
    """

    def _parse(self, filename):
        with file_open(f'file_validator/tests/test_files/{filename}', 'rb') as file:
            parser = etree.XMLParser(remove_comments=True, resolve_entities=False)
            return etree.parse(file, parser=parser).getroot()

    def _get_failed_rules(self, tree):
        issues = validate_ubl_bis3(tree)
        self.assertFalse([issue for issue in issues if issue.flag == ERROR])
        return sorted({(issue.rule_id, issue.flag) for issue in issues})

    def test_invoice(self):
        # The Belgian enterprise number (0208) of the official example has an invalid check digit.
        self.assertEqual(self._get_failed_rules(self._parse('correct_bis3_invoice.xml')), [
            ('PEPPOL-COMMON-R043', FATAL),
        ])
        self.assertEqual(self._get_failed_rules(self._parse('faulty_bis3_invoice.xml')), [
            ('BR-21', FATAL),
            ('BR-22', FATAL),
            ('BR-23', FATAL),
            ('BR-CL-14', FATAL),
            ('BR-CO-10', FATAL),
            ('BR-S-08', FATAL),
            ('PEPPOL-COMMON-R042', FATAL),
            ('PEPPOL-EN16931-R008', FATAL),
            ('PEPPOL-EN16931-R120', FATAL),
        ])

    def test_credit_note(self):
        self.assertEqual(self._get_failed_rules(self._parse('correct_bis3_credit_note.xml')), [
            ('PEPPOL-COMMON-R043', FATAL),
        ])
        self.assertEqual(self._get_failed_rules(self._parse('faulty_bis3_credit_note.xml')), [
            ('PEPPOL-COMMON-R043', FATAL),
            ('PEPPOL-EN16931-R003', FATAL),
        ])

    def test_messages(self):
        issues = validate_ubl_bis3(self._parse('faulty_bis3_credit_note.xml'))
        self.assertEqual(
            [(issue.rule_id, issue.path, issue.message) for issue in issues],
            [
                (
                    'PEPPOL-EN16931-R003',
                    '/*',
                    '[PEPPOL-EN16931-R003]-A buyer reference or purchase order reference MUST be provided.',
                ),
                (
                    'PEPPOL-COMMON-R043',
                    '/*/cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID',
                    '[PEPPOL-COMMON-R043]-Belgian enterprise number MUST be stated in the correct format.',
                ),
            ],
        )

    def test_invoice_period_first_match(self):
        """ BR-29 (document period) and BR-30 (line period) share the 'cac:InvoicePeriod' nodes of the lines: only the
        first rule declared in the pattern applies.
        """
        invoice = self._parse('correct_bis3_invoice.xml')
        for parent in (invoice.find('cac:InvoiceLine', NS), invoice):
            period = etree.SubElement(parent, etree.QName(NS['cac'], 'InvoicePeriod'))
            etree.SubElement(period, etree.QName(NS['cbc'], 'StartDate')).text = '2017-12-01'
            etree.SubElement(period, etree.QName(NS['cbc'], 'EndDate')).text = '2017-11-01'

        issues = UBLCenEn16931().validate(invoice)
        self.assertEqual([(issue.rule_id, issue.path) for issue in issues], [
            ('BR-30', '/*/cac:InvoiceLine[1]/cac:InvoicePeriod'),
            ('BR-29', '/*/cac:InvoicePeriod'),
        ])
