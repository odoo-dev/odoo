# -*- coding: utf-8 -*-
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import freeze_time, tagged
from odoo import fields


@tagged('post_install', '-at_install')
class TestAccountDebitNote(AccountTestInvoicingCommon):

    _test_user_groups = None  # FIXME list needed groups

    def test_00_debit_note_out_invoice(self):
        """ Debit Note of a regular Customer Invoice"""
        invoice = self.init_invoice('out_invoice', products=self.product_a+self.product_b)
        invoice.action_post()
        move_debit_note_wiz = self.env['account.debit.note'].with_context(active_model="account.move",
                                                                       active_ids=invoice.ids).create({
            'date': fields.Date.from_string('2019-02-01'),
            'reason': 'no reason',
            'copy_lines': True,
        })
        move_debit_note_wiz.create_debit()

        # Search for the original invoice
        debit_note = self.env['account.move'].search([('debit_origin_id', '=', invoice.id)])
        debit_note.ensure_one()
        self.assertEqual(len(debit_note.invoice_line_ids), 2, "Should have copied the invoice lines")
        self.assertEqual(debit_note.move_type, 'out_invoice', 'Type of debit note should be the same as the original invoice')
        self.assertEqual(debit_note.state, 'draft', 'We should create debit notes in draft state')

    @freeze_time('2026-01-15 02:00:00')  # 2026-01-14 21:00 in New York
    def test_debit_note_company_day(self):
        """ By default, a debit note is dated on the day of the company, not on the one of the user. """
        self.env.company.country_id = self.env.ref('base.us')
        self.env.company.tz = 'America/New_York'
        self.env.user.tz = 'Asia/Tokyo'
        invoice = self.init_invoice('out_invoice', products=self.product_a, invoice_date='2026-01-10', post=True)
        self.env['account.debit.note'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'copy_lines': True,
        }).create_debit()
        debit_note = invoice.debit_note_ids
        debit_note._post()
        company_day = fields.Date.to_date('2026-01-14')
        self.assertRecordValues(debit_note, [{'state': 'posted', 'invoice_date': company_day, 'date': company_day}])

    def test_10_debit_note_in_refund(self):
        """ Debit Note of a vendor refund (is a regular vendor bill) """
        invoice = self.init_invoice('in_refund', products=self.product_a+self.product_b)
        invoice.action_post()
        move_debit_note_wiz = self.env['account.debit.note'].with_context(active_model="account.move",
                                                                          active_ids=invoice.ids).create({
            'date': fields.Date.from_string('2019-02-01'),
            'reason': 'in order to cancel refund',
        })
        move_debit_note_wiz.create_debit()

        # Search for the original invoice
        debit_note = self.env['account.move'].search([('debit_origin_id', '=', invoice.id)])
        debit_note.ensure_one()

        self.assertFalse(debit_note.invoice_line_ids, 'We should not copy lines by default on debit notes')
        self.assertEqual(debit_note.move_type, 'in_invoice', 'Type of debit note should not be refund anymore')
        self.assertEqual(debit_note.state, 'draft', 'We should create debit notes in draft state')
