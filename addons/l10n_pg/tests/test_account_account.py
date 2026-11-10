# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestAccountAccountPG(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pg')
    def setUpClass(cls):
        super().setUpClass()

    def test_non_creditable_gst_account(self):
        """ Test that the Non-Creditable GST account cannot be deleted while it is set on the company, and can once it
        is removed from the company.
        """
        account = self.env.company.l10n_pg_non_creditable_gst_account_id
        with self.assertRaisesRegex(UserError, "Non-Creditable GST account"):
            account.unlink()

        self.env.company.l10n_pg_non_creditable_gst_account_id = False
        account.unlink()
        self.assertFalse(account.exists())
