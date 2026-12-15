from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tests.common import new_test_user
from odoo.tools import mute_logger

from odoo.addons.l10n_in import _insert_missing_hsn_codes, uninstall_hook
from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon

# Codes known to be in the GST master shipped with the module, and one known to be absent.
STEEL_FURNITURE = '94031010'
OTHER_METAL_FURNITURE = '94031090'
FURNITURE_PARTS = '94036000'
SAC_SPECIALTY_DESIGN = '998391'
HEADING_FURNITURE = '9403'
HEADING_PEN = '9601'
NOT_IN_MASTER = '12345678'


class L10nInHsnTestMixin:

    @classmethod
    def _set_hsn_digit(cls, digit, company=None):
        (company or cls.default_company).l10n_in_hsn_code_digit = digit

    @classmethod
    def _create_hsn_invoice(cls, codes, move_type='out_invoice', partner=None, taxes=None, post=False):
        if taxes is None:
            taxes = cls.sgst_purchase_5 if move_type in ('in_invoice', 'in_refund') else cls.sgst_sale_5
        return cls._create_invoice(
            move_type=move_type,
            partner_id=partner or cls.partner_a,
            invoice_date=cls.test_date,
            invoice_line_ids=[
                cls._prepare_invoice_line(price_unit=100, tax_ids=taxes, l10n_in_hsn_code=code)
                for code in codes
            ],
            post=post,
        )

    def _create_hsn_product(self, code, **vals):
        return self.env['product.template'].with_context(allowed_company_ids=self.default_company.ids).create({
            'name': "Product",
            'sale_ok': True,
            'l10n_in_hsn_code': code,
            **vals,
        })

    def _search_lines(self, lines, condition):
        return self.env['account.move.line'].search([('id', 'in', lines.ids), condition])


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nInHsnMaster(L10nInHsnTestMixin, L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The master is read-only for every user (like product_unspsc): it is only written by
        # the CSV loading, so the tests that change it do so as superuser.
        cls.HsnCode = cls.env['l10n_in.hsn.code'].sudo()
        cls.user_manager = new_test_user(
            cls.env,
            login='hsn_account_manager',
            groups='account.group_account_manager',
            company_id=cls.default_company.id,
            company_ids=[Command.set(cls.default_company.ids)],
        )

    # -------------------------------------------------------------------------
    # Master content and model
    # -------------------------------------------------------------------------

    def test_master_load_counts_and_spot_checks(self):
        self.env.cr.execute("""
            SELECT COUNT(*),
                   COUNT(*) FILTER (WHERE code !~ '^([0-9]{4}|[0-9]{6}|[0-9]{8})$'),
                   COUNT(*) FILTER (WHERE length(code) = 8 AND code LIKE '99%%'),
                   COUNT(imd.id)
              FROM l10n_in_hsn_code hsn
         LEFT JOIN ir_model_data imd
                ON imd.model = 'l10n_in.hsn.code'
               AND imd.res_id = hsn.id
               AND imd.module = 'l10n_in'
               AND imd.name = 'hsn_code_' || hsn.code
               AND imd.noupdate
        """)
        total, malformed, sac_8_digits, with_xmlid = self.env.cr.fetchone()
        self.assertTrue(22000 < total < 23000, total)
        self.assertEqual(malformed, 0)
        self.assertEqual(sac_8_digits, 0)
        self.assertEqual(with_xmlid, total)
        codes = self.HsnCode.search([('code', 'in', ['030559', '1111', '01', '99', STEEL_FURNITURE])]).mapped('code')
        self.assertEqual(sorted(codes), ['030559', STEEL_FURNITURE])
        self.assertEqual(self.env.ref(f'l10n_in.hsn_code_{STEEL_FURNITURE}').code, STEEL_FURNITURE)

    def test_master_display_name_code_dash_name(self):
        hsn_code = self.env.ref(f'l10n_in.hsn_code_{STEEL_FURNITURE}')
        self.assertEqual(hsn_code.display_name, f"{STEEL_FURNITURE} - {hsn_code.name}")
        self.assertIn("OF STEEL", hsn_code.name)
        self.assertIn("FURNITURE", hsn_code.name)

    def test_master_name_not_translatable(self):
        self.assertFalse(self.HsnCode._fields['name'].translate)

    def test_check_code_invalid_format_raises_validation_error(self):
        for code in ('99999999', '12345', '9403.1', '9403 ', '٩٤٠٣'):
            with self.subTest(code=code), self.assertRaises(ValidationError) as error:
                self.HsnCode.create({'code': code, 'name': "Invalid"})
            self.assertEqual(
                error.exception.args[0],
                f"The HSN/SAC code {code} is invalid: it must have 4, 6 or 8 digits, "
                "and SAC codes (starting with 99) at most 6 digits.",
            )
        with self.assertRaises(ValidationError):
            self.env.ref(f'l10n_in.hsn_code_{STEEL_FURNITURE}').sudo().code = '940310100'

    def test_check_code_valid_create_succeeds(self):
        hsn_code = self.HsnCode.create({'code': '94036010', 'name': "New code"})
        self.assertEqual(hsn_code.code, '94036010')
        self.assertTrue(hsn_code.active)

    def test_code_uniq_duplicate_raises(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            self.HsnCode.create({'code': STEEL_FURNITURE, 'name': "Duplicate"})
            self.env.flush_all()

    # -------------------------------------------------------------------------
    # Access rights
    # -------------------------------------------------------------------------

    def test_master_access_read_only(self):
        # Like product_unspsc, the master is read-only for everyone, account managers included:
        # it is only maintained through data/l10n_in.hsn.code.csv.
        for user in (self.user_internal, self.user_manager):
            with self.subTest(user=user.login):
                HsnCode = self.HsnCode.with_user(user)
                hsn_code = HsnCode.search([('code', '=', STEEL_FURNITURE)])
                self.assertEqual(len(hsn_code), 1)
                self.assertTrue(hsn_code.name)
                with self.assertRaises(AccessError):
                    HsnCode.create({'code': '94036010', 'name': "New code"})
                with self.assertRaises(AccessError):
                    hsn_code.name = "Renamed"
                with self.assertRaises(AccessError):
                    hsn_code.unlink()

    # -------------------------------------------------------------------------
    # Loading lifecycle
    # -------------------------------------------------------------------------

    def test_master_reload_idempotent(self):
        renamed = self.env.ref(f'l10n_in.hsn_code_{STEEL_FURNITURE}').sudo()
        archived = self.env.ref(f'l10n_in.hsn_code_{OTHER_METAL_FURNITURE}').sudo()
        renamed.name = "Renamed by hand"
        archived.active = False
        self.env.ref(f'l10n_in.hsn_code_{FURNITURE_PARTS}').sudo().unlink()
        total = self.HsnCode.with_context(active_test=False).search_count([])

        _insert_missing_hsn_codes(self.env.cr)
        self.env.invalidate_all()
        reinserted = self.env.ref(f'l10n_in.hsn_code_{FURNITURE_PARTS}')
        self.assertEqual(reinserted.code, FURNITURE_PARTS)
        self.assertTrue(reinserted.active)
        self.assertEqual(self.HsnCode.with_context(active_test=False).search_count([]), total + 1)
        self.assertEqual(renamed.name, "Renamed by hand")
        self.assertFalse(archived.active)

        _insert_missing_hsn_codes(self.env.cr)
        self.env.invalidate_all()
        self.assertEqual(self.HsnCode.with_context(active_test=False).search_count([]), total + 1)
        self.assertEqual(
            self.env['ir.model.data'].search_count([('module', '=', 'l10n_in'), ('name', '=', f'hsn_code_{FURNITURE_PARTS}')]),
            1,
        )

    def test_uninstall_hook_removes_codes_and_xmlids(self):
        uninstall_hook(self.env)
        self.env.invalidate_all()
        self.env.cr.execute("SELECT COUNT(*) FROM l10n_in_hsn_code")
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        self.env.cr.execute("SELECT COUNT(*) FROM ir_model_data WHERE model = 'l10n_in.hsn.code'")
        self.assertEqual(self.env.cr.fetchone()[0], 0)

    # -------------------------------------------------------------------------
    # Archived and added codes
    # -------------------------------------------------------------------------

    def test_master_archived_code(self):
        self._set_hsn_digit('8')
        self.env.ref(f'l10n_in.hsn_code_{STEEL_FURNITURE}').sudo().active = False
        self.assertEqual(self.HsnCode._l10n_in_get_codes_not_in_master({STEEL_FURNITURE}), {STEEL_FURNITURE})
        invoice = self._create_hsn_invoice([STEEL_FURNITURE])
        self.assertEqual(invoice.invoice_line_ids.l10n_in_hsn_issue, 'invalid')

    def test_master_added_code_accepted(self):
        self._set_hsn_digit('8')
        invoice = self._create_hsn_invoice(['94036010'])
        line = invoice.invoice_line_ids
        self.assertEqual(line.l10n_in_hsn_issue, 'invalid')

        self.HsnCode.create({'code': '94036010', 'name': "New code"})
        self.env.invalidate_all()
        self.assertFalse(line.l10n_in_hsn_issue)
        self.assertNotIn('invalid_hsn_code_length', invoice.l10n_in_warning or {})


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nInHsnWarnings(L10nInHsnTestMixin, L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.HsnCode = cls.env['l10n_in.hsn.code']
        cls._set_hsn_digit('6')

    def _issues(self, codes, digit):
        self._set_hsn_digit(digit)
        lines = self._create_hsn_invoice(codes).invoice_line_ids
        return [lines.filtered(lambda line: line.l10n_in_hsn_code == code)[:1].l10n_in_hsn_issue for code in codes]

    # -------------------------------------------------------------------------
    # Classification
    # -------------------------------------------------------------------------

    def test_hsn_issue_missing_empty_string(self):
        lines = self._create_hsn_invoice(['', False]).invoice_line_ids
        self.assertEqual(lines.mapped('l10n_in_hsn_issue'), ['missing', 'missing'])
        self.assertEqual(self._search_lines(lines, ('l10n_in_hsn_issue', '=', 'missing')), lines)
        self.assertEqual(self.HsnCode._l10n_in_get_hsn_issues({1: '', 2: None, 3: False}, {}), {1: 'missing', 2: 'missing', 3: 'missing'})

    def test_hsn_issue_non_digit(self):
        lines = self._create_hsn_invoice(['9403.10', '9403 10', '94031010\n']).invoice_line_ids
        self.assertEqual(lines.mapped('l10n_in_hsn_issue'), ['invalid'] * 3)
        self.assertEqual(self._search_lines(lines, ('l10n_in_hsn_issue', '=', 'invalid')), lines)

    def test_hsn_issue_valid_4_digits(self):
        self.assertEqual(self._issues([HEADING_PEN], '4'), [False])

    def test_hsn_issue_short(self):
        self.assertEqual(self._issues([HEADING_PEN], '6'), ['invalid'])

    def test_hsn_issue_sac_cap(self):
        self.assertEqual(self._issues([SAC_SPECIALTY_DESIGN, '9983', HEADING_FURNITURE], '8'), [False, 'invalid', 'invalid'])

    def test_hsn_issue_no_setting(self):
        self.assertEqual(self._issues([HEADING_PEN, '9403.1', NOT_IN_MASTER], False), [False, 'invalid', 'invalid'])
        invoice = self._create_hsn_invoice(['9403.1'])
        self.assertFalse(invoice.l10n_in_warning)
        product = self._create_hsn_product('9403.1')
        self.assertFalse(product.l10n_in_hsn_warning)

    def test_hsn_issue_empty_batch_no_query(self):
        with self.assertQueryCount(0):
            self.assertEqual(self.HsnCode._l10n_in_get_codes_not_in_master(set()), set())
            self.assertEqual(self.HsnCode._l10n_in_get_codes_not_in_master({'', False}), set())
            self.assertEqual(self.HsnCode._l10n_in_get_hsn_issues({}, {}), {})
            self.assertEqual(self.HsnCode._l10n_in_get_hsn_issues({1: '9403.1', 2: ''}, {1: '4'}), {1: 'invalid', 2: 'missing'})

    # -------------------------------------------------------------------------
    # Search on the issue
    # -------------------------------------------------------------------------

    def _lines_of_every_kind(self):
        self._set_hsn_digit('6')
        return self._create_hsn_invoice([
            '', '9403.10', HEADING_PEN, NOT_IN_MASTER, STEEL_FURNITURE, SAC_SPECIALTY_DESIGN,
        ]).invoice_line_ids

    def test_hsn_issue_search_invalid_filter(self):
        lines = self._lines_of_every_kind()
        self.assertEqual(
            self._search_lines(lines, ('l10n_in_hsn_issue', '=', 'invalid')).mapped('l10n_in_hsn_code'),
            ['9403.10', HEADING_PEN, NOT_IN_MASTER],
        )

    def test_hsn_issue_search_each_line_one_case(self):
        lines = self._lines_of_every_kind()
        found = self.env['account.move.line']
        for issue in ('missing', 'invalid', False):
            with self.subTest(issue=issue):
                matching = self._search_lines(lines, ('l10n_in_hsn_issue', '=', issue))
                self.assertEqual(matching, lines.filtered(lambda line: line.l10n_in_hsn_issue == issue))
                self.assertFalse(matching & found)
                found |= matching
        self.assertEqual(found, lines)

    def test_hsn_issue_search_unsupported_operator_raises(self):
        lines = self._lines_of_every_kind()
        for condition in (('l10n_in_hsn_issue', 'ilike', 'miss'), ('l10n_in_hsn_issue', '<', 'missing')):
            with self.subTest(condition=condition), self.assertRaisesRegex(UserError, "Unsupported operator"):
                self._search_lines(lines, condition)

    def test_hsn_issue_search_negated_operators(self):
        lines = self._lines_of_every_kind()
        self.assertEqual(
            self._search_lines(lines, ('l10n_in_hsn_issue', '!=', 'missing')),
            lines.filtered(lambda line: line.l10n_in_hsn_issue != 'missing'),
        )
        self.assertEqual(
            self._search_lines(lines, ('l10n_in_hsn_issue', 'not in', ['missing', 'invalid'])),
            lines.filtered(lambda line: line.l10n_in_hsn_issue not in ('missing', 'invalid')),
        )
        self.assertEqual(
            self._search_lines(lines, ('l10n_in_hsn_issue', '!=', False)),
            lines.filtered('l10n_in_hsn_issue'),
        )

    def test_hsn_issue_search_false_means_no_issue(self):
        lines = self._lines_of_every_kind()
        valid_lines = self._search_lines(lines, ('l10n_in_hsn_issue', '=', False))
        self.assertEqual(valid_lines, lines.filtered(lambda line: not line.l10n_in_hsn_issue))
        self.assertEqual(sorted(valid_lines.mapped('l10n_in_hsn_code')), [STEEL_FURNITURE, SAC_SPECIALTY_DESIGN])

    def test_hsn_issue_search_mixed_false_and_issue_union(self):
        lines = self._lines_of_every_kind()
        self.assertEqual(
            self._search_lines(lines, ('l10n_in_hsn_issue', 'in', [False, 'missing'])),
            lines.filtered(lambda line: line.l10n_in_hsn_issue in (False, 'missing')),
        )

    # -------------------------------------------------------------------------
    # Invoice banner
    # -------------------------------------------------------------------------

    def test_warning_banner_short_code_digit_key(self):
        invoice = self._create_hsn_invoice([HEADING_PEN, STEEL_FURNITURE])
        warning = invoice.l10n_in_warning['invalid_hsn_code_length']
        self.assertEqual(warning['message'], "Ensure that the HSN/SAC Code consists either 6 digits or 8 digits in invoice lines")
        self.assertEqual(warning['action']['domain'], [['id', 'in', invoice.invoice_line_ids.filtered(lambda l: l.l10n_in_hsn_code == HEADING_PEN).ids]])

    def test_warning_banner_not_in_master_no_warning(self):
        invoice = self._create_hsn_invoice([NOT_IN_MASTER, STEEL_FURNITURE])
        self.assertFalse(invoice.l10n_in_warning)
        line = invoice.invoice_line_ids.filtered(lambda l: l.l10n_in_hsn_code == NOT_IN_MASTER)
        self.assertEqual(line.l10n_in_hsn_issue, 'invalid')

    def test_warning_banner_sac_cap_no_digit_warning(self):
        self._set_hsn_digit('8')
        invoice = self._create_hsn_invoice([SAC_SPECIALTY_DESIGN, STEEL_FURNITURE])
        self.assertFalse(invoice.l10n_in_warning)

    def test_warning_banner_b2c_disabled_no_warning(self):
        self.default_company.l10n_in_disable_b2c_hsn_reporting = True
        consumer = self.env['res.partner'].create({
            'name': "Consumer",
            'country_id': self.country_in.id,
            'state_id': self.state_in_gj.id,
            'l10n_in_gst_treatment': 'consumer',
        })
        invoice = self._create_hsn_invoice([HEADING_PEN, NOT_IN_MASTER], partner=consumer)
        self.assertEqual(invoice.l10n_in_gst_treatment, 'consumer')
        self.assertNotIn('invalid_hsn_code_length', invoice.l10n_in_warning or {})

    def test_warning_banner_vendor_bill_and_refund(self):
        for move_type in ('in_invoice', 'in_refund', 'out_refund'):
            with self.subTest(move_type=move_type):
                move = self._create_hsn_invoice([HEADING_PEN, NOT_IN_MASTER], move_type=move_type)
                self.assertIn('invalid_hsn_code_length', move.l10n_in_warning)
        entry = self.env['account.move'].create({
            'move_type': 'entry',
            'line_ids': [
                Command.create({'account_id': self.company_data['default_account_revenue'].id, 'credit': 100, 'l10n_in_hsn_code': NOT_IN_MASTER}),
                Command.create({'account_id': self.company_data['default_account_receivable'].id, 'debit': 100}),
            ],
        })
        self.assertFalse(entry.l10n_in_warning)

    def test_warning_banner_query_count_constant(self):
        def count_queries(codes):
            invoice = self._create_hsn_invoice(codes)
            self.env.invalidate_all()
            invoice.invoice_line_ids.mapped('tax_ids')  # prefetch what the gating reads
            before = self.env.cr.sql_log_count
            invoice.l10n_in_warning  # noqa: B018
            return self.env.cr.sql_log_count - before

        count_queries([NOT_IN_MASTER, STEEL_FURNITURE])  # warm up the caches
        few = count_queries([NOT_IN_MASTER, STEEL_FURNITURE])
        many = count_queries([NOT_IN_MASTER, STEEL_FURNITURE] + [f'1234{i:04d}' for i in range(20)] + [SAC_SPECIALTY_DESIGN] * 10)
        self.assertEqual(few, many)

    # -------------------------------------------------------------------------
    # Product warning
    # -------------------------------------------------------------------------

    def test_product_warning_not_in_master_no_warning(self):
        product = self._create_hsn_product(NOT_IN_MASTER)
        self.assertFalse(product.l10n_in_hsn_warning)
        variant = self.env['product.product'].with_context(allowed_company_ids=self.default_company.ids).create({
            'name': "Variant", 'sale_ok': True, 'l10n_in_hsn_code': NOT_IN_MASTER,
        })
        self.assertFalse(variant.l10n_in_hsn_warning)

    def test_product_warning_sac_cap(self):
        self._set_hsn_digit('8')
        product = self._create_hsn_product(SAC_SPECIALTY_DESIGN)
        self.assertFalse(product.l10n_in_hsn_warning)

    # -------------------------------------------------------------------------
    # Views and non-regression
    # -------------------------------------------------------------------------

    def test_invoice_form_hsn_columns_use_widget(self):
        for move_type in ('out_invoice', 'in_invoice'):
            with self.subTest(move_type=move_type):
                arch = self.env['account.move'].with_context(default_move_type=move_type).get_view(
                    self.env.ref('account.view_move_form').id, 'form',
                )['arch']
                self.assertEqual(arch.count('name="l10n_in_hsn_code" widget="l10n_in_hsn_autocomplete"'), 2, arch)

    def test_shared_hsn_list_view_unchanged(self):
        arch = self.env.ref('l10n_in.view_move_line_tree_hsn_l10n_in').arch
        self.assertNotIn('l10n_in_hsn_autocomplete', arch)
        self.assertNotIn('l10n_in_hsn_issue', arch)

    def test_edi_hsn_validation_unchanged(self):
        self._set_hsn_digit('8')
        lines = self._create_hsn_invoice(['', '9403.1', '94.03', HEADING_PEN, NOT_IN_MASTER]).invoice_line_ids
        results = [line._l10n_in_check_invalid_hsn_code() for line in lines]
        self.assertIn("HSN code is not set", results[0])
        self.assertIn("Invalid HSN Code (94031)", results[1])
        self.assertFalse(results[2])  # digits extracted: 9403
        self.assertFalse(results[3])
        self.assertFalse(results[4])

    def test_not_in_master_code_saved_on_invoice_and_product(self):
        invoice = self._create_hsn_invoice([NOT_IN_MASTER])
        self.assertEqual(invoice.invoice_line_ids.l10n_in_hsn_code, NOT_IN_MASTER)
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        product = self._create_hsn_product(NOT_IN_MASTER)
        self.assertEqual(product.l10n_in_hsn_code, NOT_IN_MASTER)
        with Form(self.env['product.template']) as product_form:
            product_form.name = "Product from form"
            product_form.l10n_in_hsn_code = NOT_IN_MASTER
        self.assertEqual(product_form.record.l10n_in_hsn_code, NOT_IN_MASTER)

    def test_posted_line_hsn_still_writable(self):
        invoice = self._create_hsn_invoice([NOT_IN_MASTER], post=True)
        line = invoice.invoice_line_ids
        line.l10n_in_hsn_code = STEEL_FURNITURE
        self.assertEqual(line.l10n_in_hsn_code, STEEL_FURNITURE)
        self.assertFalse(line.l10n_in_hsn_issue)
