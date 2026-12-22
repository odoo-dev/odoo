from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.point_of_sale.tests.test_generic_localization import TestGenericLocalization
from odoo.addons.point_of_sale.tests.common import CommonPosTest
from odoo.tests import tagged


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGenericIN(TestGenericLocalization, CommonPosTest):

    _pos_partner_pos_form_fields = ['l10n_in_gst_treatment']
    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    def setUpClass(cls):
        super().setUpClass()
        cls.state_in_gj = cls.env.ref('base.state_in_gj')
        cash_pm = cls.pos_config_usd.payment_method_ids.filtered_domain([
            ('type', '=', 'cash'),
        ])
        if not cls.pos_config_usd._get_cash_payment_method():
            cls.pos_config_usd.write({
                'payment_method_ids': [(4, cash_pm[0].id)],
            })
        cls.pos_config_usd.company_id.write({
            'name': "Default Company",
            'state_id': cls.state_in_gj.id,
            'vat': "24AAGCC7144L6ZE",
            'street': "Khodiyar Chowk",
            'street2': "Sala Number 3",
            'city': "Amreli",
            'zip': "365220",
        })
        cls.whiteboard_pen.write({
            'l10n_in_hsn_code': '1111',
        })

        cls.wall_shelf.write({
            'l10n_in_hsn_code': '2222',
        })

    def test_generic_localization(self):
        _, html = super().test_generic_localization()
        self.assertTrue("HSN Code" in html)
        self.assertTrue("Tax Invoice" in html)

    def _get_refund_receipt_html(self, to_invoice=False):
        payment_method = self.pos_config_usd.payment_method_ids[0]
        order = self.create_pos_order(
            [(self.product_a, 1)],
            customer=self.partner_a,
            to_invoice=to_invoice,
            payment_method=payment_method,
        )
        refund = self.refund_pos_order(order, payment_method, -order.amount_total)
        return refund.order_receipt_generate_html()

    def test_refund_order_receipt(self):
        self.assertIn("R-INVOICE", self._get_refund_receipt_html())

    def test_refund_invoice_order_receipt(self):
        self.assertIn("Tax R-Invoice", self._get_refund_receipt_html(to_invoice=True))
