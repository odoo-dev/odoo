from datetime import date, datetime

from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import Form, RecordCapturer, freeze_time, tagged


# 18:00 on January 14 in New York, 08:00 on January 15 in Tokyo, 12:00 on January 15 in Auckland
NOW = '2026-01-14 23:00:00'
COMPANY_DAY = date(2026, 1, 14)
USER_DAY = date(2026, 1, 15)


@tagged('post_install', '-at_install')
class TestAccountMoveCompanyTimezone(AccountTestInvoicingCommon):
    """ Documents are dated in the timezone of their company, whoever posts them. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.country_id = cls.env.ref('base.us')
        cls.company.tz = 'America/New_York'
        cls.env.user.tz = 'Asia/Tokyo'

    def _create_nz_company(self):
        company = self.setup_other_company(name='NZ Company')['company']
        company.country_id = self.env.ref('base.nz')
        company.tz = 'Pacific/Auckland'
        return company

    def _create_undated_invoice(self):
        return self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_a.id,
            'invoice_line_ids': [Command.create({'name': 'line', 'price_unit': 100.0})],
        })

    @freeze_time(NOW)
    def test_invoice_date_company_day(self):
        invoice = self._create_undated_invoice()
        invoice.action_post()
        self.assertRecordValues(invoice, [{'invoice_date': COMPANY_DAY, 'date': COMPANY_DAY}])

    @freeze_time(NOW)
    def test_invoice_date_company_tz_outside_country(self):
        """ A timezone outside the country of the company is a guess: the one of the user is used,
        and the one of the company only for a user without timezone. """
        self.assertFalse(self.company.tz_outside_country)
        self.company.tz = 'America/Bogota'
        self.assertTrue(self.company.tz_outside_country)
        for user_tz, expected_date in (('Asia/Tokyo', USER_DAY), (False, COMPANY_DAY)):
            with self.subTest(user_tz=user_tz):
                self.env.user.tz = user_tz
                invoice = self._create_undated_invoice()
                invoice.action_post()
                self.assertEqual(invoice.invoice_date, expected_date)

    @freeze_time(NOW)
    def test_post_entry_dated_company_tomorrow(self):
        """ An entry dated on the user's day, but tomorrow for the company, is posted tomorrow. """
        invoice = self._create_invoice_one_line(price_unit=100, invoice_date=USER_DAY)
        self.assertEqual(invoice._get_moves_requiring_confirmation(), invoice)
        invoice._post()
        self.assertRecordValues(invoice, [{'state': 'draft', 'auto_post': 'at_date'}])

    @freeze_time(NOW)
    def test_autopost_company_day(self):
        """ The cron posts the entries of each company once its own day is reached. """
        company_nz = self._create_nz_company()
        invoice_us = self._create_invoice_one_line(price_unit=100, invoice_date=USER_DAY)
        invoice_nz = self._create_invoice_one_line(price_unit=100, invoice_date=USER_DAY, company_id=company_nz)
        (invoice_us + invoice_nz).auto_post = 'at_date'

        with self.enter_registry_test_mode():
            self.env.ref('account.ir_cron_auto_post_draft_entry').method_direct_trigger()

        self.assertRecordValues(invoice_us + invoice_nz, [{'state': 'draft'}, {'state': 'posted'}])

    def test_autopost_at_8_for_company(self):
        """ The cron triggers itself to run at 8:00 in the timezone of each company, here on the day
        DST starts in New York, and doesn't post the entries of the day before that hour. """
        entry_date = date(2026, 3, 8)
        invoice_us = self._create_invoice_one_line(price_unit=100, invoice_date=entry_date)
        invoice_nz = self._create_invoice_one_line(price_unit=100, invoice_date=entry_date, company_id=self._create_nz_company())
        invoices = invoice_us + invoice_nz
        invoices.auto_post = 'at_date'

        cron = self.env.ref('account.ir_cron_auto_post_draft_entry')
        posted_at = {}
        now = datetime(2026, 3, 7, 11, 30)  # daily run, at 00:30 on March 8 in Auckland
        while now < datetime(2026, 3, 9):
            with (
                freeze_time(now),
                self.enter_registry_test_mode(),
                RecordCapturer(self.env['ir.cron.trigger'].sudo(), [('cron_id', '=', cron.id)]) as capture,
            ):
                cron.method_direct_trigger()
            for invoice in invoices.filtered(lambda move: move.state == 'posted'):
                posted_at.setdefault(invoice, now)
            next_run = capture.records.call_at
            self.assertGreater(next_run, now)
            now = next_run

        self.assertEqual(posted_at, {
            invoice_nz: datetime(2026, 3, 7, 19),  # UTC+13
            invoice_us: datetime(2026, 3, 8, 12),  # UTC-4, UTC-5 the day before
        })

    @freeze_time(NOW)
    def test_payment_date_company_day(self):
        self.assertEqual(self.env['account.payment'].default_get(['date'])['date'], COMPANY_DAY)
        invoice = self._create_invoice_one_line(price_unit=100, invoice_date=COMPANY_DAY, post=True)
        wizard = self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({})
        self.assertEqual(wizard.payment_date, COMPANY_DAY)

    @freeze_time(NOW)
    def test_wizards_use_company_of_documents(self):
        """ The wizards are dated on the day of the company of the selected
        documents, also when another company is the active one. """
        company_nz = self._create_nz_company()
        invoice = self._create_invoice_one_line(price_unit=100, invoice_date=COMPANY_DAY, post=True)
        env = self.env(context={**self.env.context, 'allowed_company_ids': (company_nz + self.company).ids})
        on_invoice = {'active_model': 'account.move', 'active_ids': invoice.ids}
        on_lines = {'active_model': 'account.move.line', 'active_ids': invoice.line_ids.ids}
        on_revenue = {'active_model': 'account.move.line', 'active_ids': invoice.invoice_line_ids.ids}

        for model, context in (('account.move.reversal', on_invoice), ('account.automatic.entry.wizard', on_revenue)):
            with self.subTest(model=model):
                self.assertEqual(Form(env[model].with_context(context)).date, COMPANY_DAY)

        for context in (on_invoice, on_lines):
            wizard = env['account.payment.register'].with_context(context).create({})
            self.assertEqual(wizard.payment_date, COMPANY_DAY)

        reversal = env['account.move.reversal'].with_context(on_invoice).create({'journal_id': invoice.journal_id.id})
        reversal.modify_moves()
        self.assertRecordValues(invoice.reversal_move_ids, [{'state': 'posted', 'date': COMPANY_DAY}])
        self.assertEqual(invoice.payment_state, 'reversed')
