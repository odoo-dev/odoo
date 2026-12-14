from decimal import Decimal

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nUzEdi(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('uz')
    def setUpClass(cls):
        super().setUpClass()
        cls.company_data['company'].partner_id.write({
            'vat': '203456789',
            'street': 'Amir Temur 1',
            'city': 'Tashkent',
            'additional_identifiers': {'UZ_EN': '402118559023'},
        })
        cls.company_bank = cls.env['res.partner.bank'].create({
            'partner_id': cls.company_data['company'].partner_id.id,
            'account_number': '20208000900100001010',
            'clearing_number': '00014',
            'bank_name': 'Uzpromstroybank',
            'allow_out_payment': True,
            'country_id': cls.env.ref('base.uz').id,
        })
        cls.partner_uz = cls.env['res.partner'].create({
            'name': 'UZ Customer',
            'country_id': cls.env.ref('base.uz').id,
            'vat': '301234567',
            'street': 'Navoi 5',
            'city': 'Tashkent',
        })
        cls.uom_unit.l10n_uz_edi_uom_code = '1'
        cls.product_a.l10n_uz_edi_ikpu_code = '08112001001000000'
        cls.tax_sale_12 = cls.env['account.chart.template'].ref('l10n_uz_tax_sale_12')

    def _create_uz_invoice(self, **kwargs):
        return self._create_invoice(**{
            'partner_id': self.partner_uz.id,
            'invoice_date': '2026-01-15',
            'l10n_uz_edi_contract_number': 'C-1',
            'l10n_uz_edi_contract_date': '2026-01-01',
            'invoice_line_ids': [self._prepare_invoice_line(
                product_id=self.product_a, quantity=10, price_unit=50000, tax_ids=self.tax_sale_12,
            )],
            **kwargs,
        })

    def test_post_and_canonical_document(self):
        invoice = self._create_uz_invoice(post=True)
        self.assertRecordValues(invoice, [{
            'l10n_uz_edi_state': 'to_send',
            'l10n_uz_edi_risk_status': 'unknown',
            'l10n_uz_edi_invoice_type': 'standard',
        }])

        document = invoice._l10n_uz_edi_build_canonical_document()
        self.assertEqual(document['seller']['bank'], {'account': '20208000900100001010', 'mfo': '00014', 'name': 'Uzpromstroybank'})
        self.assertEqual(document['buyer']['inn'], '301234567')
        self.assertDictEqual(document['lines'][0], {
            'line_number': 1,
            'ikpu_code': '08112001001000000',
            'ikpu_name': None,
            'package_code': None,
            'description': 'product_a',
            'uom_code': '1',
            'quantity': Decimal('10'),
            'unit_price_excl_vat': Decimal('50000.00'),
            'line_total_excl_vat': Decimal('500000.00'),
            'vat_rate': 'standard',
            'vat_amount': Decimal('60000.00'),
            'line_total_incl_vat': Decimal('560000.00'),
        })
        self.assertEqual(document['totals']['total_incl_vat'], Decimal('560000.00'))

    def test_post_reports_every_missing_data(self):
        self.company_bank.clearing_number = False
        self.partner_uz.vat = False
        invoice = self._create_uz_invoice(l10n_uz_edi_contract_date=False)
        with self.assertRaises(UserError) as error:
            invoice.action_post()
        message = str(error.exception)
        self.assertIn("missing an MFO code", message)
        self.assertIn("Set the TIN (9 digits) or PINFL (14 digits) on customer 'UZ Customer'.", message)
        self.assertIn("Enter the contract number and date", message)
        self.assertEqual(invoice.state, 'draft')

    def test_credit_and_debit_note_types(self):
        invoice = self._create_uz_invoice(post=True)
        credit_note = invoice._reverse_moves()
        self.assertRecordValues(credit_note, [{
            'l10n_uz_edi_invoice_type': 'corrective',
            'l10n_uz_edi_original_move_id': invoice.id,
        }])
        with self.assertRaises(ValidationError):
            credit_note.l10n_uz_edi_invoice_type = 'standard'

        debit_note = self.env['account.debit.note'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({'copy_lines': True}).create_debit()
        debit_note = self.env['account.move'].browse(debit_note['res_id'])
        self.assertRecordValues(debit_note, [{
            'l10n_uz_edi_invoice_type': 'additional',
            'l10n_uz_edi_original_move_id': invoice.id,
        }])

        with self.assertRaises(ValidationError):
            invoice.l10n_uz_edi_invoice_type = 'corrective'

    def test_reset_to_draft(self):
        invoice = self._create_uz_invoice(post=True)
        invoice.button_draft()
        self.assertFalse(invoice.l10n_uz_edi_state)

        invoice.action_post()
        invoice.l10n_uz_edi_operator_uid = 'abc'
        with self.assertRaises(UserError):
            invoice.button_draft()

    def test_mfo_format(self):
        self.assertEqual(self.company_bank.clearing_label_id, self.env.ref('l10n_uz_edi.clearing_label_uz'))
        with self.assertRaises(ValidationError):
            self.company_bank.clearing_number = '12A45'
