from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import RecordCapturer

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestAccountMoveDeferredNumbering(AccountTestInvoicingCommon):
    """ The moves whose numbering is deferred are posted without a number, and numbered later in the order of their
    date, see account.move._is_numbering_deferred """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data['default_journal_sale']

    def setUp(self):
        super().setUp()
        journal = self.journal
        self.startPatcher(patch.object(
            self.env.registry['account.move'], '_is_numbering_deferred', autospec=True,
            side_effect=lambda move: move.journal_id == journal,
        ))

    def _post_invoice(self, invoice_date='2024-01-10'):
        return self._create_invoice(invoice_date=invoice_date, journal_id=self.journal.id, post=True)

    def test_post_without_number(self):
        invoice = self._post_invoice()
        self.assertRecordValues(invoice, [{'state': 'posted', 'name': '/', 'payment_reference': False}])
        self.assertTrue(invoice._is_awaiting_number())
        self.assertEqual(invoice.display_name, "Invoice Awaiting Number")
        with self.assertRaisesRegex(UserError, "can not be printed before they get their number"):
            self.env['ir.actions.report']._render_qweb_pdf('account.account_invoices', invoice.ids)
        with self.assertRaisesRegex(UserError, "can not be reversed before they get their number"):
            invoice._reverse_moves()

        # Not numbered when posted again
        invoice.button_draft()
        self.assertRecordValues(invoice, [{'state': 'draft', 'name': '/'}])
        invoice.action_post()
        self.assertEqual(invoice.name, '/')

        # Never numbered: can be deleted once reset to draft
        invoice.button_draft()
        invoice.unlink()

    def test_numbered_in_date_order(self):
        later = self._post_invoice('2024-01-20')
        earlier = self._post_invoice('2024-01-10')
        self.assertEqual((later + earlier)._set_deferred_name(), earlier + later)
        self.assertRecordValues(earlier + later, [
            {'name': 'INV/2024/00001', 'payment_reference': 'INV/2024/00001'},
            {'name': 'INV/2024/00002', 'payment_reference': 'INV/2024/00002'},
        ])
        self.assertEqual(earlier.display_name, 'INV/2024/00001')
        self.assertFalse(earlier._is_awaiting_number())
        self.assertFalse(earlier._set_deferred_name(), "A numbered move is not numbered again")

    def test_rejected_number_is_free(self):
        """ The number of a move numbered in a savepoint rolled back, e.g. rejected by the authority, is given to the
        next move """
        rejected = self._post_invoice()
        accepted = self._post_invoice()
        with self.env.cr.savepoint() as savepoint:
            rejected._set_deferred_name()
            self.assertEqual(rejected.name, 'INV/2024/00001')
            savepoint.rollback()
        self.assertEqual(rejected.name, '/')
        accepted._set_deferred_name()
        self.assertEqual(accepted.name, 'INV/2024/00001')

    def test_numbered_after_lock_date(self):
        """ Numbering a posted move does not change its accounting: it is allowed in a locked period """
        invoice = self._post_invoice()
        self.company_data['company'].fiscalyear_lock_date = '2024-01-31'
        invoice._set_deferred_name()
        self.assertEqual(invoice.name, 'INV/2024/00001')

    def test_hashed_once_numbered(self):
        self.journal.restrict_mode_hash_table = True
        invoice = self._post_invoice()
        self.assertFalse(invoice.inalterable_hash)
        invoice._set_deferred_name()
        self.assertTrue(invoice.inalterable_hash)

    def test_sent_once_numbered(self):
        invoice = self._post_invoice()
        cron = self.env.ref('account.ir_cron_account_move_send')
        self.env['account.move.send']._generate_and_send_invoices(invoice, sending_methods=['manual'])
        self.assertTrue(invoice.sending_data)
        self.assertFalse(invoice.invoice_pdf_report_file)

        with self.enter_registry_test_mode():
            cron.method_direct_trigger()
        self.assertTrue(invoice.sending_data, "Not sent before being numbered")
        self.assertFalse(invoice.invoice_pdf_report_file)

        with RecordCapturer(self.env['ir.cron.trigger'].sudo(), [('cron_id', '=', cron.id)]) as triggers:
            invoice._set_deferred_name()
        self.assertTrue(triggers.records)
        with self.enter_registry_test_mode():
            cron.method_direct_trigger()
        self.assertFalse(invoice.sending_data)
        self.assertTrue(invoice.invoice_pdf_report_file)
