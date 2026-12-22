from odoo.tests import tagged
from odoo.addons.point_of_sale.tests.common import PosHttpCommon


@tagged('post_install', '-at_install')
class TestAutofill(PosHttpCommon):
    _test_user_groups = None  # FIXME list needed groups

    def test_01_pos_number_autofill(self):
        self.partner_full.write({'phone': '9876543210'})
        self.pos_config_usd.with_user(self.pos_user).open_ui()
        self.pos_config_usd.module_pos_sms = True
        self.start_tour(
            "/pos/ui?config_id=%d" % self.pos_config_usd.id,
            'AutofillTour',
            login="pos_user",
        )
