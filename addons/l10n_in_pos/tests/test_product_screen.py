from odoo.addons.point_of_sale.tests.test_generic_localization import TestGenericLocalization
from odoo.tests import tagged


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGenericIN(TestGenericLocalization):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pos_config_usd.company_id.write({
            'country_id': cls.env.ref("base.in")
        })

    def test_product_long_press_india(self):
        """ Test the long press on product to open the product info """
        self.pos_config_usd.company_id.country_id.vat_label = 'Should stay GST even after editing vat_label'

        self.env['product.product'].create({
            'name': 'Test Product',
            'list_price': 100,
            'available_in_pos': True,
        })
        self.pos_config_usd.with_user(self.pos_user).open_ui()
        self.start_pos_tour('test_product_long_press_india')
