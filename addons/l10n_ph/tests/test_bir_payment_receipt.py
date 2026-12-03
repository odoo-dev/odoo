from odoo.tests import tagged

from odoo.addons.l10n_ph.tests.common import TestPhCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestBirPaymentReceipt(TestPhCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice = cls._create_invoice(
            partner_id=cls.partner_a,
            post=True,
            invoice_line_ids=[cls._prepare_invoice_line(product_id=cls.product_a)],
        )
        cls.payment = cls._register_payment(cls.invoice, payment_date='2026-11-23')
        bill = cls._create_invoice(
            move_type='in_invoice',
            partner_id=cls.partner_a,
            post=True,
            invoice_line_ids=[cls._prepare_invoice_line(product_id=cls.product_a)],
        )
        cls.vendor_payment = cls._register_payment(bill)

    def test_bir_receipt_content(self):
        """ Customer payments of PH companies get the BIR receipt, other payments the standard one. """
        html = self._render(self.payment, report='l10n_ph.report_bir_payment_receipt')
        self.assertIn('Received From:', html)
        self.assertIn('NOT VALID FOR CLAIM', html)
        self.assertIn('Total Paid Amount', html)
        self.assertIn(
            self.env['ir.qweb.field.monetary'].value_to_html(self.payment.amount, {'display_currency': self.payment.currency_id}),
            html,
        )

        html = self._render(self.vendor_payment, report='l10n_ph.report_bir_payment_receipt')
        self.assertNotIn('Received From:', html)

    def test_send_receipts_attach_bir_receipt(self):
        """ Sending receipts attaches the BIR receipt to customer payments only, without changing the template. """
        receipt_template = self.env.ref('account.mail_template_data_payment_receipt')
        payments = self.payment + self.vendor_payment
        render_results = receipt_template._generate_template(payments.ids, ('report_template_ids',))
        # Without wkhtmltopdf (test mode), reports are rendered as HTML: compare names without extension.
        self.assertEqual(
            {
                res_id: [name.rsplit('.', 1)[0] for name, _content in values['attachments']]
                for res_id, values in render_results.items()
            },
            {
                self.payment.id: [f'{self.partner_a.name}_{self.payment.name}_23-11-2026'],
                self.vendor_payment.id: ['Report'],
            },
        )
        self.assertEqual(receipt_template.report_template_ids, self.env.ref('account.action_report_payment_receipt'))
