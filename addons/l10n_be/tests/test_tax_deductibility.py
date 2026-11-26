from odoo import Command
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestTaxDeductibility(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('be')
    def setUpClass(cls):
        super().setUpClass()
        ChartTemplate = cls.env['account.chart.template']
        cls.tax_21_s = ChartTemplate.ref('attn_VAT-IN-V82-21-S')
        cls.tax_21_eu_g = ChartTemplate.ref('attn_VAT-IN-V82-21-EU-G')
        cls.account_raw_materials = ChartTemplate.ref('a600')
        cls.account_car_rental = ChartTemplate.ref('a610200')
        cls.account_vat_recoverable = ChartTemplate.ref('a411')
        cls.account_vat_intra_eu = ChartTemplate.ref('a451055')

    def _create_bill(self, lines, move_type='in_invoice'):
        return self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': self.partner_a.id,
            'invoice_date': '2026-01-01',
            'invoice_line_ids': [
                Command.create({
                    'name': 'line',
                    'price_unit': price_unit,
                    'tax_ids': [Command.set(tax.ids)],
                    **values,
                })
                for price_unit, tax, values in lines
            ],
        })

    def _tag_names(self, line):
        return set(line.tax_tag_ids.mapped('name'))

    def _deductible_amount(self, move):
        return sum(move.line_ids.filtered(lambda line: line.account_id == self.account_vat_recoverable).mapped('balance'))

    def _create_epd_bill(self, computation):
        payment_term = self.env['account.payment.term'].create({
            'name': '2% discount',
            'early_discount': True,
            'discount_percentage': 2,
            'discount_days': 10,
            'early_pay_discount_computation': computation,
            'line_ids': [Command.create({'value': 'percent', 'value_amount': 100.0, 'nb_days': 30})],
        })
        bill = self._create_bill([(1000.0, self.tax_21_s, {'account_id': self.account_car_rental.id})])
        bill.invoice_payment_term_id = payment_term
        return bill

    def test_deductibility_from_account(self):
        """ 21% S with 35% deductibility: the non-deductible part stays on the expense account. """
        bill = self._create_bill([(1200.0, self.tax_21_s, {'account_id': self.account_car_rental.id})])
        product_line = bill.invoice_line_ids
        self.assertEqual(product_line.tax_deductibility, 0.35)

        tax_lines = bill.line_ids.filtered('tax_line_id').sorted('balance')
        self.assertRecordValues(tax_lines, [
            {
                'name': '21% S D35%',
                'account_id': self.account_vat_recoverable.id,
                'balance': 88.2,
                'tax_deductibility': 0.35,
            },
            {
                'name': '21% S ND65%',
                'account_id': self.account_car_rental.id,
                'balance': 163.8,
                'tax_deductibility': 0.35,
            },
        ])
        self.assertEqual(self._tag_names(tax_lines[0]), {'59'})
        # Without non-deductible repartition line, the base configuration is used (and it is out of the tax closing).
        base_rep_line = self.tax_21_s.invoice_repartition_line_ids.filtered(lambda x: x.repartition_type == 'base')
        self.assertEqual(tax_lines[1].tax_repartition_line_id, base_rep_line)
        self.assertFalse(base_rep_line.use_in_tax_closing)
        self.assertEqual(self._tag_names(tax_lines[1]), self._tag_names(product_line))
        self.assertEqual(bill.amount_total, 1452.0)

    def test_deductibility_on_line_with_reverse_charge(self):
        """ 21% EU G with 35% deductibility: the explicit non-deductible line only reports its own grids. """
        bill = self._create_bill([(100.0, self.tax_21_eu_g, {
            'account_id': self.account_raw_materials.id,
            'tax_deductibility': 0.35,
        })])
        tax_lines = bill.line_ids.filtered('tax_line_id').sorted('balance')
        self.assertRecordValues(tax_lines, [
            {'name': '21% EU G', 'account_id': self.account_vat_intra_eu.id, 'balance': -21.0},
            {'name': '21% EU G D35%', 'account_id': self.account_vat_recoverable.id, 'balance': 7.35},
            {'name': '21% EU G ND65%', 'account_id': self.account_raw_materials.id, 'balance': 13.65},
        ])
        self.assertEqual(self._tag_names(tax_lines[0]), {'55'})
        self.assertEqual(self._tag_names(tax_lines[1]), {'59'})
        self.assertEqual(self._tag_names(tax_lines[2]), {'82'})
        self.assertEqual(bill.amount_total, 100.0)

    def test_deductibility_sources(self):
        """ The deductibility of the account is multiplied by the general prorata of the company when partially subject
        to VAT, depending on the activity the purchases are used for. A manual value replaces the default one, the tax
        lines following it.
        """
        self.env.company.write({'vat_regime': 'partially_subject', 'tax_deduction_prorata': 0.9})
        bill = self._create_bill([
            (1000.0, self.tax_21_s, {'account_id': self.account_car_rental.id}),
            (1000.0, self.tax_21_s, {'account_id': self.account_raw_materials.id}),
        ])
        car_line = bill.invoice_line_ids[0]
        self.assertEqual(bill.invoice_line_ids.mapped('tax_deductibility'), [0.35, 1.0])
        # 210 * 0.35 * 0.9 + 210 * 0.9
        self.assertAlmostEqual(self._deductible_amount(bill), 66.15 + 189.0)
        details = car_line.tax_deductibility_details
        self.assertEqual([source['rate'] for source in details['sources']], [0.35])
        self.assertFalse(details['is_manual'])
        self.assertAlmostEqual(details['prorata'], 0.9)
        self.assertAlmostEqual(details['effective'], 0.315)

        # Manual value.
        car_line.tax_deductibility = 0.3
        details = car_line.tax_deductibility_details
        self.assertTrue(details['is_manual'])
        self.assertAlmostEqual(details['default'], 0.35)
        self.assertAlmostEqual(details['effective'], 0.27)
        self.assertAlmostEqual(self._deductible_amount(bill), 56.7 + 189.0)

        # Fully deductible purchases (taxed activity) escape the prorata, nothing is deductible for the exempt activity.
        bill.tax_deduction_allocation = 'deductible'
        self.assertAlmostEqual(self._deductible_amount(bill), 63.0 + 210.0)
        bill.tax_deduction_allocation = 'non_deductible'
        self.assertAlmostEqual(self._deductible_amount(bill), 0.0)
        self.assertEqual(car_line.tax_deductibility_details['allocation'], 'non_deductible')

        # Fully deductible: a single tax line, as without deductibility.
        self.env.company.vat_regime = 'subject'
        car_line.tax_deductibility = 1.0
        self.assertRecordValues(bill.line_ids.filtered('tax_line_id'), [
            {'name': '21% S', 'account_id': self.account_vat_recoverable.id, 'balance': 420.0},
        ])

    def test_not_subject_nothing_deductible(self):
        self.env.company.vat_regime = 'not_subject'
        bill = self._create_bill([(1000.0, self.tax_21_s, {'account_id': self.account_car_rental.id})])
        self.assertEqual(bill.invoice_line_ids.tax_deductibility, 0.0)
        self.assertRecordValues(bill.line_ids.filtered('tax_line_id'), [
            {'name': '21% S', 'account_id': self.account_car_rental.id, 'balance': 210.0},
        ])

    def test_reversal_keeps_deductibility(self):
        bill = self._create_bill([(1000.0, self.tax_21_s, {'account_id': self.account_raw_materials.id, 'tax_deductibility': 0.4})])
        bill.action_post()
        reversal = bill._reverse_moves()
        self.assertEqual(reversal.invoice_line_ids.tax_deductibility, 0.4)
        self.assertRecordValues(reversal.line_ids.filtered('tax_line_id').sorted('balance'), [
            {'name': '21% S ND60%', 'account_id': self.account_raw_materials.id, 'balance': -126.0},
            {'name': '21% S D40%', 'account_id': self.account_vat_recoverable.id, 'balance': -84.0},
        ])

    def test_receipt_not_deductible(self):
        """ A receipt is not a valid invoice: nothing is deductible, until it is converted into a bill. """
        receipt = self._create_bill([(1000.0, self.tax_21_s, {'account_id': self.account_raw_materials.id})], move_type='in_receipt')
        self.assertEqual(receipt.invoice_line_ids.tax_deductibility, 0.0)
        self.assertEqual(receipt.invoice_line_ids.tax_deductibility_details['sources'][0]['rate'], 0.0)
        self.assertRecordValues(receipt.line_ids.filtered('tax_line_id'), [
            {'name': '21% S', 'account_id': self.account_raw_materials.id, 'balance': 210.0},
        ])

        with Form(receipt) as receipt_form:
            receipt_form.move_type = 'in_invoice'
        self.assertEqual(receipt.invoice_line_ids.tax_deductibility, 1.0)
        self.assertAlmostEqual(self._deductible_amount(receipt), 210.0)
        self.assertAlmostEqual(receipt.amount_total, 1210.0)

    def test_entries_deductibility(self):
        """ Journal entries (e.g. bank fees) and reconcile models follow the deductibility of their accounts too. """
        entry = self.env['account.move'].create({
            'move_type': 'entry',
            'date': '2026-01-01',
            'line_ids': [
                Command.create({
                    'name': 'car',
                    'account_id': self.account_car_rental.id,
                    'debit': 1000.0,
                    'tax_ids': [Command.set(self.tax_21_s.ids)],
                }),
                Command.create({
                    'name': 'counterpart',
                    'account_id': self.company_data['default_account_payable'].id,
                    'credit': 1210.0,
                }),
            ],
        })
        self.assertEqual(entry.line_ids.filtered(lambda line: line.name == 'car').tax_deductibility, 0.35)
        self.assertAlmostEqual(self._deductible_amount(entry), 73.5)

        model = self.env['account.reconcile.model'].create({
            'name': 'Car fees',
            'line_ids': [Command.create({
                'account_id': self.account_car_rental.id,
                'tax_ids': [Command.set(self.tax_21_s.ids)],
            })],
        })
        self.assertEqual(model.line_ids.tax_deductibility, 0.35)

    def test_early_payment_discount_follows_deductibility(self):
        """ The tax discounted by an early payment discount is split like the tax of the discounted lines. """
        bill = self._create_epd_bill('mixed')
        epd_lines = bill.line_ids.filtered(lambda line: line.display_type == 'epd' and line.tax_ids)
        self.assertEqual(epd_lines.tax_deductibility, 0.35)
        # Tax computed on 980: 205.8, of which 35% is deductible.
        self.assertAlmostEqual(self._deductible_amount(bill), 72.03)

    def test_early_payment_discount_included_follows_deductibility(self):
        """ When paying with an early payment discount computed on the taxes ('included'), only the deductible part of
        the discounted tax is taken back from the recoverable VAT.
        """
        bill = self._create_epd_bill('included')
        bill.action_post()
        payment = self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
            'payment_date': '2026-01-05',
        })._create_payments()
        # 2% of 1210: 20 of base and 4.20 of tax, of which 35% (1.47) was deductible.
        self.assertAlmostEqual(self._deductible_amount(payment.move_id), -1.47)
        car = payment.move_id.line_ids.filtered(lambda line: line.account_id == self.account_car_rental)
        self.assertAlmostEqual(sum(car.mapped('balance')), -2.73)

    def test_prorata_regularization(self):
        """ Once the definitive prorata is known, the taxes deducted on the purchases of mixed use are regularized: the
        difference moves from the expense accounts to the deductible tax account (grid 62 when in favor of the company).
        """
        self.env.company.write({'vat_regime': 'partially_subject', 'tax_deduction_prorata': 0.8})
        bill = self._create_bill([
            (1000.0, self.tax_21_s, {'account_id': self.account_car_rental.id}),
            (1000.0, self.tax_21_s, {'account_id': self.account_raw_materials.id}),
        ])
        taxed_bill = self._create_bill([(1000.0, self.tax_21_s, {'account_id': self.account_raw_materials.id})])
        taxed_bill.tax_deduction_allocation = 'deductible'
        (bill + taxed_bill).action_post()
        # 210 * 0.35 * 0.8 + 210 * 0.8
        self.assertAlmostEqual(self._deductible_amount(bill), 58.8 + 168.0)

        regularization = self.env.company._create_tax_deduction_prorata_regularization(
            '2026-01-01', '2026-12-31', 0.9, '2026-12-31', self.company_data['default_journal_misc'],
        )
        # With 90%: 210 * 0.35 * 0.9 + 210 * 0.9 = 66.15 + 189.
        self.assertRecordValues(regularization.line_ids.sorted('balance'), [
            {'account_id': self.account_raw_materials.id, 'balance': -21.0, 'tax_line_id': False},
            {'account_id': self.account_car_rental.id, 'balance': -7.35, 'tax_line_id': False},
            {'account_id': self.account_vat_recoverable.id, 'balance': 28.35, 'tax_line_id': self.tax_21_s.id},
        ])
        self.assertEqual(self._tag_names(regularization.line_ids.filtered('tax_line_id')), {'62'})
        regularization.action_post()
        self.assertAlmostEqual(self._deductible_amount(bill + regularization), 66.15 + 189.0)
