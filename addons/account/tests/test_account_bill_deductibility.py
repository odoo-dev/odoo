from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import Form, tagged


@tagged('post_install', '-at_install')
class TestAccountBillPartialDeductibility(AccountTestInvoicingCommon):

    _test_user_groups = None  # FIXME list needed groups

    def test_simple_bill_partial_deductibility(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -115.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].quantity = 2
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 200.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -50.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 7.5,    'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 22.5,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -230.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 50.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].price_unit = 50.0
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -115.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].deductible_percentage = 1.0
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',      'name': 'Partial item', 'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'tax',          'name': '15%',          'balance': 15.0,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term', 'name': False,          'balance': -115.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].deductible_percentage = 0.75
        bill.action_post()
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',                        'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',                        'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                                 'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                                 'balance': -115.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': bill.name + ' - private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': bill.name + ' - private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
            ],
            {}
        )

        bill.button_draft()
        bill.invoice_line_ids[0].deductible_percentage = 0.99
        bill.action_post()
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',                        'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',                        'balance': -1.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                                 'balance': 14.85,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                                 'balance': -115.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': bill.name + ' - private use (taxes)', 'balance': 0.15,   'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': bill.name + ' - private use',         'balance': 1.0,    'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_identical_lines(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                }),
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 50.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 7.5,    'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 22.5,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -230.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_several_invoice_lines(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item 1',
                    'price_unit': 100,
                    'quantity': 3,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                }),
                Command.create({
                    'name': 'Partial item 2',
                    'price_unit': 150,
                    'quantity': 1,
                    'deductible_percentage': 0.80,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                }),
                Command.create({
                    'name': 'Full item',
                    'price_unit': 200,
                    'quantity': 1,
                    'deductible_percentage': 1.00,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                }),
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Full item',            'balance': 200.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'product',                      'name': 'Partial item 1',       'balance': 300.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'product',                      'name': 'Partial item 2',       'balance': 150.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item 1',       'balance': -75.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item 2',       'balance': -30.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 105.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 15.75,  'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 81.75,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -747.5, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_different_taxes(self):
        tax_21 = self.tax_purchase_a.copy({
            'name': '21%',
            'amount': 21,
        })
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [
                        Command.set((self.tax_purchase_a + tax_21).ids),
                    ],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id, tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id, tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id, tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 5.25,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '21%',                  'balance': 15.75,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -136.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_several_lines_with_different_taxes(self):
        tax_21 = self.tax_purchase_a.copy({
            'name': '21%',
            'amount': 21,
        })
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item 1',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [
                        Command.set(self.tax_purchase_a.ids),
                    ],
                }),
                Command.create({
                    'name': 'Partial item 2',
                    'price_unit': 120,
                    'quantity': 2,
                    'deductible_percentage': 0.50,
                    'tax_ids': [
                        Command.set(tax_21.ids),
                    ],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item 1',       'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'product',                      'name': 'Partial item 2',       'balance': 240.0,  'tax_ids': [tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item 1',       'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item 2',       'balance': -120.0, 'tax_ids': [tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 120.0,  'tax_ids': [tax_21.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 25.2,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '21%',                  'balance': 25.2,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -405.4, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_discounts(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'discount': 50,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 50.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -12.5, 'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 12.5,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 1.88,  'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 5.62,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -57.5, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_with_cash_rounding(self):
        cash_rounding = self.env['account.cash.rounding'].create({
            'name': 'Rounding 10',
            'rounding_method': 'HALF-UP',
            'rounding': 10,
            'profit_account_id': self.cash_rounding_a.profit_account_id.id,
            'loss_account_id': self.cash_rounding_a.loss_account_id.id,
        })
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_cash_rounding_id': cash_rounding.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'rounding',                     'name': 'Rounding 10',          'balance' : 5.0,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -120.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_simple_refund_partial_deductibility(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_refund',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': -100.0, 'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': -3.75,  'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': -11.25, 'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': 115.0,  'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_non_deductible_tax_in_tax_totals(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': '2024-01-01',
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        expected_values = {
            'same_tax_base': True,
            'currency_id': self.env.company.currency_id.id,
            'base_amount_currency': 100.0,
            'tax_amount_currency': 15.0,
            'total_amount_currency': 115.0,
            'subtotals': [
                {
                    'name': "Untaxed Amount",
                    'base_amount_currency': 100.0,
                    'tax_amount_currency': 15.0,
                    'tax_groups': [
                        {
                            'id': self.tax_purchase_a.tax_group_id.id,
                            'non_deductible_tax_amount': -3.75,
                            'non_deductible_tax_amount_currency': -3.75,
                            'base_amount_currency': 100.0,
                            'tax_amount_currency': 15.0,
                            'display_base_amount_currency': 100.0,
                        },
                    ],
                },
            ],
        }
        self._assert_tax_totals_summary(bill.tax_totals, expected_values)

    def test_bill_partial_deductibility_foreign_currency(self):
        currency = self.setup_other_currency('EUR')
        with Form(self.env['account.move'].with_context(default_move_type='in_invoice')) as bill_form:
            bill_form.partner_id = self.partner_a
            bill_form.currency_id = currency
            bill_form.invoice_date = '2017-01-01'
            with bill_form.invoice_line_ids.new() as line_form:
                line_form.name = 'Partial item'
                line_form.price_unit = 100.0
                line_form.deductible_percentage = 0.75
                line_form.tax_ids.clear()
                line_form.tax_ids.add(self.tax_purchase_a)
            tax_group = bill_form.tax_totals['subtotals'][0]['tax_groups'][0]
            self.assertEqual(tax_group['non_deductible_tax_amount_currency'], -3.75)
            self.assertEqual(tax_group['non_deductible_tax_amount'], -1.88)
        bill = bill_form.save()

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'amount_currency': 100.0,  'balance': 50.0},  # noqa: E241
                {'display_type': 'non_deductible_product',       'amount_currency': -25.0,  'balance': -12.5},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'amount_currency': 25.0,   'balance': 12.5},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'amount_currency': 3.75,   'balance': 1.88},  # noqa: E241
                {'display_type': 'tax',                          'amount_currency': 11.25,  'balance': 5.62},  # noqa: E241
                {'display_type': 'payment_term',                 'amount_currency': -115.0, 'balance': -57.5},  # noqa: E241
            ],
            {}
        )

    def test_refund_non_deductible_tax_in_tax_totals(self):
        refund = self.env['account.move'].create({
            'move_type': 'in_refund',
            'partner_id': self.partner_a.id,
            'invoice_date': '2024-01-01',
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        expected_values = {
            'same_tax_base': True,
            'currency_id': self.env.company.currency_id.id,
            'base_amount_currency': 100.0,
            'tax_amount_currency': 15.0,
            'total_amount_currency': 115.0,
            'subtotals': [
                {
                    'name': "Untaxed Amount",
                    'base_amount_currency': 100.0,
                    'tax_amount_currency': 15.0,
                    'tax_groups': [
                        {
                            'id': self.tax_purchase_a.tax_group_id.id,
                            'non_deductible_tax_amount': -3.75,
                            'non_deductible_tax_amount_currency': -3.75,
                            'base_amount_currency': 100.0,
                            'tax_amount_currency': 15.0,
                            'display_base_amount_currency': 100.0,
                        },
                    ],
                },
            ],
        }
        self._assert_tax_totals_summary(refund.tax_totals, expected_values)

    def test_bill_partial_deductibility_with_reverse_charge(self):
        tax_reverse_charge = self.env['account.tax'].create({
            'name': 'Reverse Charge 20%',
            'amount_type': 'percent',
            'amount': 20.0,
            'type_tax_use': 'purchase',
            'invoice_repartition_line_ids': [
                Command.create({'repartition_type': 'base'}),
                Command.create({'repartition_type': 'tax', 'factor_percent': 100.0, 'account_id': self.company_data['default_account_tax_purchase'].id}),
                Command.create({'repartition_type': 'tax', 'factor_percent': -100.0, 'account_id': self.company_data['default_account_tax_purchase'].id}),
            ],
            'refund_repartition_line_ids': [
                Command.create({'repartition_type': 'base'}),
                Command.create({'repartition_type': 'tax', 'factor_percent': 100.0, 'account_id': self.company_data['default_account_tax_purchase'].id}),
                Command.create({'repartition_type': 'tax', 'factor_percent': -100.0, 'account_id': self.company_data['default_account_tax_purchase'].id}),
            ],
        })

        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [
                Command.create({
                    'name': 'RC Partial Item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.60,
                    'tax_ids': [Command.set(tax_reverse_charge.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'RC Partial Item',       'balance': 100.0,   'tax_ids': [tax_reverse_charge.id]},
                {'display_type': 'non_deductible_product',       'name': 'RC Partial Item',       'balance': -40.0,   'tax_ids': [tax_reverse_charge.id]},
                {'display_type': 'non_deductible_product_total', 'name': 'private use',          'balance': 40.0,    'tax_ids': [tax_reverse_charge.id]},
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)',  'balance': 8.0,     'tax_ids': []},
                {'display_type': 'tax',                          'name': 'Reverse Charge 20%',    'balance': -20.0,   'tax_ids': []},
                {'display_type': 'tax',                          'name': 'Reverse Charge 20%',    'balance': 12.0,    'tax_ids': []},
                {'display_type': 'payment_term',                 'name': False,                   'balance': -100.0,  'tax_ids': []},
            ],
            {}
        )

    def test_simple_receipt_partial_deductibility(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_receipt',
            'partner_id': self.partner_a.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(self.tax_purchase_a.ids)],
                })
            ]
        })

        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -115.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].quantity = 2
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 200.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -50.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 7.5,    'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 22.5,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -230.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 50.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].price_unit = 50.0
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',         'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',         'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': 'private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                  'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                  'balance': -115.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': 'private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].deductible_percentage = 1.0
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',      'name': 'Partial item', 'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'tax',          'name': '15%',          'balance': 15.0,   'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term', 'name': False,          'balance': -115.0, 'tax_ids': []},  # noqa: E241
            ],
            {}
        )

        bill.invoice_line_ids[0].deductible_percentage = 0.75
        bill.action_post()
        self.assertInvoiceValues(
            bill,
            [
                {'display_type': 'product',                      'name': 'Partial item',                        'balance': 100.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_product',       'name': 'Partial item',                        'balance': -25.0,  'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'tax',                          'name': '15%',                                 'balance': 11.25,  'tax_ids': []},  # noqa: E241
                {'display_type': 'payment_term',                 'name': False,                                 'balance': -115.0, 'tax_ids': []},  # noqa: E241
                {'display_type': 'non_deductible_product_total', 'name': bill.name + ' - private use',         'balance': 25.0,   'tax_ids': [self.tax_purchase_a.id]},  # noqa: E241
                {'display_type': 'non_deductible_tax',           'name': bill.name + ' - private use (taxes)', 'balance': 3.75,   'tax_ids': []},  # noqa: E241
            ],
            {}
        )

    def test_bill_partial_deductibility_private_use_tax_data(self):
        """ The private use lines must carry the same tax data (taxes, grids, tax repartition lines) as the regular lines
        so that the full base/tax amounts are reported in the tax reports.
        """
        tax = self.tax_purchase_a
        base_tag, tax_tag = self.env['account.account.tag'].create([
            {'name': name, 'applicability': 'taxes', 'country_id': tax.country_id.id}
            for name in ('base grid', 'tax grid')
        ])
        tax.invoice_repartition_line_ids.filtered(lambda rep: rep.repartition_type == 'base').tag_ids = base_tag
        tax_rep = tax.invoice_repartition_line_ids.filtered(lambda rep: rep.repartition_type == 'tax')
        tax_rep.tag_ids = tax_tag
        private_account = self.company_data['default_journal_purchase'].non_deductible_account_id \
            or self.company_data['default_journal_purchase'].default_account_id

        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_a.id,
            'invoice_date': '2024-01-01',
            'invoice_line_ids': [
                Command.create({
                    'name': 'Partial item',
                    'price_unit': 100,
                    'quantity': 1,
                    'deductible_percentage': 0.75,
                    'tax_ids': [Command.set(tax.ids)],
                })
            ]
        })

        expected_lines = [
            {'display_type': 'product',                      'balance': 100.0,  'tax_ids': tax.ids, 'tax_tag_ids': base_tag.ids, 'tax_line_id': False,  'tax_repartition_line_id': False,       'tax_base_amount': 0.0},   # noqa: E241
            {'display_type': 'non_deductible_product',       'balance': -25.0,  'tax_ids': tax.ids, 'tax_tag_ids': base_tag.ids, 'tax_line_id': False,  'tax_repartition_line_id': False,       'tax_base_amount': 0.0},   # noqa: E241
            {'display_type': 'non_deductible_product_total', 'balance': 25.0,   'tax_ids': tax.ids, 'tax_tag_ids': base_tag.ids, 'tax_line_id': False,  'tax_repartition_line_id': False,       'tax_base_amount': 0.0},   # noqa: E241
            {'display_type': 'non_deductible_tax',           'balance': 3.75,   'tax_ids': [],      'tax_tag_ids': tax_tag.ids,  'tax_line_id': tax.id, 'tax_repartition_line_id': tax_rep.id, 'tax_base_amount': 25.0},  # noqa: E241
            {'display_type': 'tax',                          'balance': 11.25,  'tax_ids': [],      'tax_tag_ids': tax_tag.ids,  'tax_line_id': tax.id, 'tax_repartition_line_id': tax_rep.id, 'tax_base_amount': 75.0},  # noqa: E241
            {'display_type': 'payment_term',                 'balance': -115.0, 'tax_ids': [],      'tax_tag_ids': [],           'tax_line_id': False,  'tax_repartition_line_id': False,       'tax_base_amount': 0.0},   # noqa: E241
        ]
        self.assertInvoiceValues(bill, expected_lines, {})

        private_lines = bill.line_ids.filtered(lambda line: line.display_type in ('non_deductible_product_total', 'non_deductible_tax'))
        self.assertEqual(private_lines.account_id, private_account)

        # The grids are reporting the full amounts.
        self.assertEqual(sum(bill.line_ids.filtered(lambda line: base_tag in line.tax_tag_ids).mapped('balance')), 100.0)
        self.assertEqual(sum(bill.line_ids.filtered(lambda line: tax_tag in line.tax_tag_ids).mapped('balance')), 15.0)

        # The private use tax line is only linked to the private use base line in the tax details.
        domain = [('move_id', '=', bill.id)]
        tax_details_query = self.env['account.move.line']._get_query_tax_details_from_domain(domain)
        self.env.flush_all()
        self.cr.execute(tax_details_query)
        tax_details = self.cr.dictfetchall()
        base_amount_per_tax_line = {}
        tax_amount_per_tax_line = {}
        for tax_detail in tax_details:
            tax_line = self.env['account.move.line'].browse(tax_detail['tax_line_id'])
            base_amount_per_tax_line.setdefault(tax_line.display_type, 0.0)
            base_amount_per_tax_line[tax_line.display_type] += tax_detail['base_amount']
            tax_amount_per_tax_line.setdefault(tax_line.display_type, 0.0)
            tax_amount_per_tax_line[tax_line.display_type] += tax_detail['tax_amount']
        self.assertEqual(base_amount_per_tax_line, {'tax': 75.0, 'non_deductible_tax': 25.0})
        self.assertEqual(tax_amount_per_tax_line, {'tax': 11.25, 'non_deductible_tax': 3.75})

        # The private use tax line is updated, not recreated.
        private_tax_line = bill.line_ids.filtered(lambda line: line.display_type == 'non_deductible_tax')
        bill.invoice_line_ids.quantity = 2
        self.assertRecordValues(private_tax_line, [{'balance': 7.5, 'tax_base_amount': 50.0, 'tax_tag_ids': tax_tag.ids}])
        bill.invoice_line_ids.quantity = 1

        bill.action_post()
        self.assertRecordValues(private_tax_line, [{
            'name': f'{bill.name} - private use (taxes)',
            'balance': 3.75,
            'tax_base_amount': 25.0,
            'tax_tag_ids': tax_tag.ids,
            'tax_repartition_line_id': tax_rep.id,
        }])

        # Removing the private use removes all the private use lines.
        bill.button_draft()
        bill.invoice_line_ids.deductible_percentage = 1.0
        self.assertFalse(bill.line_ids.filtered(lambda line: line.display_type in ('non_deductible_product', 'non_deductible_product_total', 'non_deductible_tax')))
        self.assertRecordValues(bill.line_ids.filtered('tax_line_id'), [{'balance': 15.0, 'tax_base_amount': 100.0}])
