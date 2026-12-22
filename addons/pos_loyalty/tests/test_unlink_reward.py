# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.addons.pos_loyalty.tests.common import CommonPosLoyaltyTest
from odoo.tests.common import tagged


@tagged('-at_install', 'post_install')
class TestUnlinkReward(CommonPosLoyaltyTest):
    _test_user_groups = None  # FIXME list needed groups

    def test_pos_unlink_reward(self):
        self.create_pos_order(
            [(self.twenty_dollars_no_tax.product_variant_id, 5, 0, {'reward_id': self.twenty_dollars_reward.id})],
            customer=self.partner_lowe,
            state='draft',
        )
        # A reward used by a saved order cannot be deleted (the UI offers no archive
        # action), so unlink archives it instead of removing it.
        self.twenty_dollars_reward.unlink()
        self.assertTrue(self.twenty_dollars_reward.exists())
        self.assertFalse(self.twenty_dollars_reward.active)
