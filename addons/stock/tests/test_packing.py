# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.addons.stock.tests.common import TestStockCommon


class TestPacking(TestStockCommon):
    """ Packages: put in pack, package propagation, and negative-quant
    reconciliation.
    """

    _test_user_groups = ('stock.group_stock_user',)

    # ---- Put in pack ----

    def test_put_in_pack_splits_partially_picked_line_into_separate_packages(self):
        """ Calling `action_put_in_pack()` on a partially-picked move packs
        the picked portion and splits off a fresh, unpacked line for what's
        left - calling it again for that remainder packs it into a
        different package, not the same one. """
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 2)
        delivery = self._deliver(moves=[(self.product, 2)], validate=False)
        delivery.action_confirm()
        delivery.action_assign()
        self._check_inventory(self.product, {self.stock_location: 0})

        delivery.move_ids.quantity = 1
        delivery.action_put_in_pack()
        delivery.action_assign()

        self._check_inventory(self.product, {self.stock_location: 0})
        self.assertEqual(len(delivery.move_line_ids), 2)
        remaining_line = delivery.move_line_ids.filtered(lambda ml: not ml.result_package_id)
        self.assertEqual(remaining_line.quantity_product_uom, 1)

        remaining_line.quantity = 1
        delivery.action_put_in_pack()

        self.assertEqual(len(delivery.move_line_ids), 2)
        self.assertNotEqual(delivery.move_line_ids[0].result_package_id, delivery.move_line_ids[1].result_package_id)
        self._check_inventory(self.product, {self.stock_location: 0})

        delivery.move_ids.picked = True
        delivery.button_validate()

        self._check_inventory(self.product, {self.stock_location: 0, self.customer_location: 2})

    def test_put_in_pack_packs_multiple_reserved_lines_together_in_one_call(self):
        """ A single `action_put_in_pack()` call packs every reserved-but-
        unpicked line on the picking into the same package, even across
        different products/moves. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 2)
        delivery = self._deliver(moves=[(self.product, 1), (other_product, 2)], validate=False)
        delivery.action_confirm()
        delivery.action_assign()
        self._check_inventory(self.product, {self.stock_location: 0})
        self._check_inventory(other_product, {self.stock_location: 0})

        delivery.action_put_in_pack()

        self.assertEqual(len(delivery.move_line_ids), 2)
        line_product = delivery.move_line_ids.filtered(lambda ml: ml.product_id == self.product)
        line_other = delivery.move_line_ids.filtered(lambda ml: ml.product_id == other_product)
        self.assertEqual(line_product.quantity, 1)
        self.assertEqual(line_other.quantity, 2)
        self.assertEqual(line_product.result_package_id, line_other.result_package_id)

    def test_put_in_pack_separate_calls_use_separate_packages(self):
        """ Packing each product with its own `action_put_in_pack()` call -
        instead of one call covering both - lands them in different
        packages. """
        other_product = self._create_product(name='Other Product')
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_location, 1)
        self.env['stock.quant']._update_available_quantity(other_product, self.stock_location, 2)
        delivery = self._deliver(moves=[(self.product, 1), (other_product, 2)], validate=False)
        delivery.action_confirm()
        delivery.action_assign()
        self._check_inventory(self.product, {self.stock_location: 0})
        self._check_inventory(other_product, {self.stock_location: 0})
        line_product = delivery.move_line_ids.filtered(lambda ml: ml.product_id == self.product)
        line_other = delivery.move_line_ids.filtered(lambda ml: ml.product_id == other_product)

        line_product.quantity = 1
        line_product.picked = True
        delivery.action_put_in_pack()
        line_other.quantity = 2
        line_other.picked = True
        delivery.action_put_in_pack()

        self.assertEqual(len(delivery.move_line_ids), 2)
        self.assertNotEqual(line_product.result_package_id, line_other.result_package_id)

    # ---- Removal strategy: least-packages ----

    def _set_least_packages_strategy(self):
        """ Give `self.product` its own dedicated category, forcing the
        least-packages removal strategy on it - scoped to this test only
        (rolls back with the transaction, same as any other test state). """
        least_packages_strategy = self.env['product.removal'].search([('method', '=', 'least_packages')])
        category = self.env['product.category'].with_user(self.user_stock_manager).create({
            'name': 'Least Packages', 'removal_strategy_id': least_packages_strategy.id,
        })
        self.product.with_user(self.user_stock_manager).categ_id = category

    def _generate_packaged_stock(self, loose_qty=0, packages=()):
        """ Receive `self.product` into stock: `loose_qty` units with no
        package, plus one separate `stock.package` for each
        `{'qty_per_package': ..., 'package_count': ...}` dict in `packages`
        (e.g. `{'qty_per_package': 5, 'package_count': 10}` is 10 packages
        of 5 units each - 50 units total, in 10 packages). """
        move = self._create_move(self.product, self.supplier_location, self.stock_location)
        move._action_confirm()

        new_packages = self.env['stock.package'].create([{}] * sum(p['package_count'] for p in packages))
        move_line_vals = [{'quantity': loose_qty}] if loose_qty else []
        for pack in packages:
            for _dummy in range(pack['package_count']):
                package, new_packages = new_packages[0], new_packages[1:]
                move_line_vals.append({'quantity': pack['qty_per_package'], 'result_package_id': package.id})
        for vals in move_line_vals:
            vals.update({
                'move_id': move.id,
                'product_id': self.product.id,
                'uom_id': self.product.uom_id.id,
                'location_id': self.supplier_location.id,
                'location_dest_id': self.stock_location.id,
            })
        self.env['stock.move.line'].create(move_line_vals)
        move.picked = True
        move._action_done()

    def test_least_packages_strategy_prefers_a_whole_matching_package(self):
        """ The least-packages removal strategy prefers taking one whole
        matching package over loose units, even when loose units alone
        would be enough. """
        self._set_least_packages_strategy()
        self._generate_packaged_stock(loose_qty=2000, packages=[
            {'qty_per_package': 5, 'package_count': 10},
            {'qty_per_package': 50, 'package_count': 10},
            {'qty_per_package': 1000, 'package_count': 2},
        ])

        move = self._create_move(self.product, self.stock_location, self.customer_location, product_uom_qty=1000)
        move._action_confirm()
        move._action_assign()

        self.assertEqual(len(move.move_line_ids), 1)
        self.assertTrue(move.move_line_ids.package_id)

    def test_least_packages_strategy_picks_the_minimal_set_of_packages(self):
        """ The least-packages removal strategy picks the smallest possible
        number of packages/lines that exactly cover the demand. """
        self._set_least_packages_strategy()
        self._generate_packaged_stock(packages=[
            {'qty_per_package': 5, 'package_count': 10},
            {'qty_per_package': 50, 'package_count': 10},
            {'qty_per_package': 1000, 'package_count': 2},
        ])

        move = self._create_move(self.product, self.stock_location, self.customer_location, product_uom_qty=1280)
        move._action_confirm()
        move._action_assign()

        self.assertEqual(len(move.move_line_ids), 12)
        self.assertRecordValues(
            move.move_line_ids,
            [{'quantity_product_uom': 1000}] + [{'quantity_product_uom': 50}] * 5 + [{'quantity_product_uom': 5}] * 6)

    def test_least_packages_strategy_falls_back_to_the_best_leaf_when_no_exact_match(self):
        """ When no combination of packages exactly matches the demand, the
        strategy falls back to the best leaf found by its A* search. """
        self._set_least_packages_strategy()
        self._generate_packaged_stock(loose_qty=2, packages=[
            {'qty_per_package': 5, 'package_count': 2},
            {'qty_per_package': 10, 'package_count': 5},
        ])

        move = self._create_move(self.product, self.stock_location, self.customer_location, product_uom_qty=13)
        move._action_confirm()
        move._action_assign()

        self.assertEqual(len(move.move_line_ids), 2)
        self.assertRecordValues(move.move_line_ids, [{'quantity_product_uom': 10}, {'quantity_product_uom': 3}])
        self.assertEqual(move.move_line_ids[1].package_id.quant_ids.quantity, 5)

    def test_least_packages_strategy_returns_everything_when_stock_is_short(self):
        """ When there isn't enough stock to fill the demand at all, the
        strategy just returns everything available. """
        self._set_least_packages_strategy()
        self._generate_packaged_stock(loose_qty=2, packages=[
            {'qty_per_package': 5, 'package_count': 2},
            {'qty_per_package': 10, 'package_count': 5},
        ])

        move = self._create_move(self.product, self.stock_location, self.customer_location, product_uom_qty=90)
        move._action_confirm()
        move._action_assign()

        self.assertEqual(len(move.move_line_ids), 8)
        self.assertRecordValues(
            move.move_line_ids,
            [{'quantity_product_uom': 2}] + [{'quantity_product_uom': 10}] * 5 + [{'quantity_product_uom': 5}] * 2)
