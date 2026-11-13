from odoo import api, models, Command
from odoo.tools import frozendict
from odoo.tools.float_utils import float_is_zero, float_repr, float_round

from collections import defaultdict

import copy
import math


class AccountTax(models.Model):
    _inherit = 'account.tax'

    # -------------------------------------------------------------------------
    # HELPERS IN BOTH PYTHON/JAVASCRIPT (account_tax.js / account_tax.py)
    # -------------------------------------------------------------------------

    # -------------------------------------------------------------------------
    # FLOAT UTILS
    # -------------------------------------------------------------------------

    @api.model
    def _distribute_delta(self, delta, weights, rounding=None):
        """ Spread a delta (e.g. a rounding difference) proportionally to the absolute value of the weights.

        Every part has the sign of 'delta', whatever the sign of its weight. Since the absolute values are used,
        the result stays stable when the weights compensate each other.
        When 'rounding' is set, the largest remainder method is used: the parts are rounded and sum up exactly to
        the rounded delta, each one being at most one 'rounding' away from its exact share.

        :param delta:       The amount to spread.
        :param weights:     A list of weights.
        :param rounding:    The optional rounding of the parts.
        :return:            A list of amounts, one per weight.
        """
        total_weight = sum(abs(weight) for weight in weights)
        if not total_weight:
            return [0.0] * len(weights)

        norm_weights = [abs(weight) / total_weight for weight in weights]
        delta_sign = -1 if delta < 0.0 else 1
        if not rounding:
            return [delta_sign * norm_weight * abs(delta) for norm_weight in norm_weights]

        # Each weight first receives the integer part of its share (expressed in number of 'rounding').
        # Then, the remaining units are given to the biggest remainders, the biggest weight first in case of tie.
        # That way, no part is moved by more than one unit from its exact share. For example, a share of
        # 37799.9982 cents always gives 37800 cents, whatever the rounding of the others.
        nb_of_units = round(abs(float_round(delta, precision_rounding=rounding)) / rounding)
        shares = [norm_weight * nb_of_units for norm_weight in norm_weights]
        nb_of_units_per_weight = [math.floor(share) for share in shares]
        parts = [delta_sign * nb * rounding for nb in nb_of_units_per_weight]
        remaining_units = nb_of_units - sum(nb_of_units_per_weight)
        indexes = sorted(
            range(len(weights)),
            key=lambda i: (shares[i] - nb_of_units_per_weight[i], norm_weights[i]),
            reverse=True,
        )
        for i in indexes[:remaining_units]:
            parts[i] += delta_sign * rounding
        return parts

    @api.model
    def _distribute_by_sign(self, weights, total_amount, plus_amount, neg_amount, rounding=None):
        """ Distribute 'plus_amount' on the positive weights and 'neg_amount' on the negative ones.

        Working on each sign separately keeps the results symmetrical: reversing the sign of all the amounts and weights
        (e.g. an invoice and its refund) gives exactly the opposite results.
        An amount having no weight to be distributed on goes to the weights having the opposite sign.
        When 'rounding' is set, the amount having the biggest magnitude is rounded and the other one takes the rest of
        the rounded total, so the parts always sum up to the rounded total.

        :param weights:         A list of weights.
        :param total_amount:    The total amount being 'plus_amount' + 'neg_amount'. It is passed explicitly to round the
                                original total and not a sum altered by the float arithmetic.
        :param plus_amount:     The amount to distribute on the positive weights.
        :param neg_amount:      The amount to distribute on the negative weights.
        :param rounding:        The optional rounding of the parts.
        :return:                A list of amounts, one per weight.
        """
        plus_indexes = [i for i, weight in enumerate(weights) if weight >= 0]
        neg_indexes = [i for i, weight in enumerate(weights) if weight < 0]
        if not any(weights[i] for i in plus_indexes):
            plus_amount, neg_amount = 0.0, plus_amount + neg_amount
        elif not neg_indexes:
            plus_amount, neg_amount = plus_amount + neg_amount, 0.0

        if rounding:
            total_amount = float_round(total_amount, precision_rounding=rounding)
            if abs(plus_amount) >= abs(neg_amount):
                plus_amount = float_round(plus_amount, precision_rounding=rounding)
                neg_amount = float_round(total_amount - plus_amount, precision_rounding=rounding)
            else:
                neg_amount = float_round(neg_amount, precision_rounding=rounding)
                plus_amount = float_round(total_amount - neg_amount, precision_rounding=rounding)

        parts = [0.0] * len(weights)
        for amount, indexes in ((plus_amount, plus_indexes), (neg_amount, neg_indexes)):
            sign_weights = [weights[i] for i in indexes]
            for i, part in zip(indexes, self._distribute_delta(amount, sign_weights, rounding=rounding)):
                parts[i] = part
        return parts

    @api.model
    def _distribute_amount(self, amount, weights, rounding=None):
        """ Split an amount proportionally to the signed weights: part_i = amount * weight_i / sum(weights).
        e.g. 4.62 on the weights [11.55, -6.93] gives [11.55, -6.93].

        When 'rounding' is set, the parts are rounded and sum up exactly to the rounded amount (see '_distribute_by_sign').
        Use '_distribute_delta' instead to spread a delta: with weights compensating each other, the signed proportions
        can be much bigger than the amount itself.

        :param amount:      The amount to split.
        :param weights:     A list of weights.
        :param rounding:    The optional rounding of the parts.
        :return:            A list of amounts, one per weight.
        """
        sum_plus_weight = sum(weight for weight in weights if weight >= 0)
        sum_neg_weight = sum(weight for weight in weights if weight < 0)
        sum_weight = sum_plus_weight + sum_neg_weight
        if sum_weight:
            plus_amount = amount * sum_plus_weight / sum_weight
            neg_amount = amount * sum_neg_weight / sum_weight
        elif amount >= 0:
            # The weights compensate each other: there is no proportion to follow so the amount goes to the weights
            # having its sign.
            plus_amount, neg_amount = amount, 0.0
        else:
            plus_amount, neg_amount = 0.0, amount
        return self._distribute_by_sign(weights, amount, plus_amount, neg_amount, rounding=rounding)

    @api.model
    def _distribute_sum(self, amounts, weights=None, rounding=None):
        """ Sum the amounts and distribute the total back proportionally to the weights.

        With 'rounding', it rounds globally a list of raw amounts: the parts are rounded and sum up exactly to the
        rounded total. The amounts having a positive weight are distributed on the positive weights and the amounts
        having a negative weight on the negative ones (see '_distribute_by_sign').

        :param amounts:     A list of amounts to sum.
        :param weights:     An optional list of weights, one per amount. By default, the amounts themselves.
        :param rounding:    The optional rounding of the parts.
        :return:            A list of amounts, one per amount.
        """
        if weights is None:
            weights = amounts
        plus_amount = sum(amount for amount, weight in zip(amounts, weights) if weight >= 0)
        neg_amount = sum(amount for amount, weight in zip(amounts, weights) if weight < 0)
        return self._distribute_by_sign(weights, sum(amounts), plus_amount, neg_amount, rounding=rounding)

    @api.model
    def _get_delta_amount_to_reach_target(
        self,
        target_amount,
        target_currency,
        raw_current_amount,
        raw_current_amount_precision_digits,
        target_amount_precision_digits=None,
    ):
        """ Get the minimum missing amount having 'raw_current_amount_precision_digits' as precision
        to be added to 'raw_current_amount' to give 'target_amount' after rounding using 'target_currency'.

        :param target_amount:                       The amount to reach after rounding the raw amount using 'target_currency'.
        :param target_currency:                     The currency used to round 'target_amount'.
        :param raw_current_amount:                  The raw amount that needs to reach 'target_amount'.
        :param raw_current_amount_precision_digits: The precision of the delta returned by this method.
        :return:
            Suppose 'raw_current_amount' is expressed with 'raw_current_amount_precision_digits'.
            Then, the delta returned by this method will be expressed with 'raw_current_amount_precision_digits'
            such as target_currency.round(raw_current_amount + delta) == target_amount
        """
        target_amount_sign = -1 if target_amount < 0.0 else 1
        raw_current_amount_rounding = math.pow(10, -raw_current_amount_precision_digits)
        if target_currency:
            target_amount_rounding = target_currency.rounding
        else:
            target_amount_rounding = math.pow(10, -target_amount_precision_digits)
        tolerance_bounds = (
            float_round(
                abs(target_amount) + (target_amount_rounding / 2) - raw_current_amount_rounding,
                precision_digits=raw_current_amount_precision_digits,
            ),
            float_round(
                abs(target_amount) - (target_amount_rounding / 2),
                precision_digits=raw_current_amount_precision_digits,
            ),
        )

        signed_raw_current_amount = target_amount_sign * raw_current_amount
        if signed_raw_current_amount > tolerance_bounds[0]:
            delta_raw_amount = tolerance_bounds[0] - signed_raw_current_amount
        elif signed_raw_current_amount < tolerance_bounds[1]:
            delta_raw_amount = tolerance_bounds[1] - signed_raw_current_amount
        else:
            return 0.0

        return float_round(target_amount_sign * delta_raw_amount, precision_digits=raw_current_amount_precision_digits)

    # -------------------------------------------------------------------------
    # GENERIC REPRESENTATION OF BUSINESS OBJECTS & METHODS
    # -------------------------------------------------------------------------

    @api.model
    def _export_base_line_extra_tax_data(self, base_line):
        """ Export the extra values about the taxes engine into the extra_tax_data json field.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_line: A base line generated by '_prepare_base_line_for_taxes_computation'.
        :return: A dictionary to be stored into the 'extra_tax_data' field.
        """
        results = {}
        if base_line['computation_key']:
            results['computation_key'] = base_line['computation_key']

        store_source_data = False
        if base_line['manual_total_excluded_currency'] is not None:
            results['manual_total_excluded_currency'] = base_line['manual_total_excluded_currency']
            store_source_data = True
        if base_line['manual_total_excluded'] is not None:
            results['manual_total_excluded'] = base_line['manual_total_excluded']
            store_source_data = True
        if base_line['manual_tax_amounts']:
            results['manual_tax_amounts'] = base_line['manual_tax_amounts']
            store_source_data = True

        if store_source_data:
            results.update({
                'currency_id': base_line['currency_id'].id,
                'price_unit': base_line['price_unit'],
                'discount': base_line['discount'],
                'quantity': base_line['quantity'],
                'rate': base_line['rate'],
            })
        return results

    @api.model
    def _import_base_line_extra_tax_data(self, base_line, extra_tax_data):
        """ Import the 'extra_tax_data' json value into the base line passed as parameter.
        For 'manual_tax_amounts', if the setup of the base line has been manually edited, we don't import the custom tax amounts from
        'extra_tax_data.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_line:       A base line generated by '_prepare_base_line_for_taxes_computation'.
        :param extra_tax_data:  The value stored in one of the 'extra_tax_data' field.
        :return:                The values to be added into the base line.
        """
        results = {}
        if extra_tax_data and extra_tax_data.get('computation_key'):
            results['computation_key'] = extra_tax_data['computation_key']

        manual_tax_amounts = extra_tax_data.get('manual_tax_amounts') or {} if extra_tax_data else None
        extra_tax_data_tax_ids = set(manual_tax_amounts or {})
        sorted_taxes = base_line['tax_ids']._flatten_taxes_and_sort_them()[0]
        if (
            extra_tax_data
            and extra_tax_data.get('currency_id')
            and base_line['currency_id'].id == extra_tax_data['currency_id']
            and base_line['currency_id'].compare_amounts(base_line['price_unit'], extra_tax_data['price_unit']) == 0
            and base_line['currency_id'].compare_amounts(base_line['discount'], extra_tax_data['discount']) == 0
            and base_line['currency_id'].compare_amounts(base_line['quantity'], extra_tax_data['quantity']) == 0
            and len(sorted_taxes) == len(extra_tax_data_tax_ids)
            and all(str(tax.id) in extra_tax_data_tax_ids for tax in sorted_taxes)
        ):
            results['price_unit'] = extra_tax_data['price_unit']

            if base_line['rate'] and extra_tax_data.get('rate'):
                delta_rate = base_line['rate'] / extra_tax_data['rate']
            else:
                delta_rate = 1.0

            if 'manual_total_excluded_currency' in extra_tax_data:
                results['manual_total_excluded_currency'] = extra_tax_data['manual_total_excluded_currency']
            if 'manual_total_excluded' in extra_tax_data:
                results['manual_total_excluded'] = extra_tax_data['manual_total_excluded'] / delta_rate

            if manual_tax_amounts:
                results['manual_tax_amounts'] = {}
                for tax_id_str, amounts in extra_tax_data['manual_tax_amounts'].items():
                    results['manual_tax_amounts'][tax_id_str] = dict(amounts)
                    if 'tax_amount' in amounts:
                        results['manual_tax_amounts'][tax_id_str]['tax_amount'] /= delta_rate
                    if 'base_amount' in amounts:
                        results['manual_tax_amounts'][tax_id_str]['base_amount'] /= delta_rate

        return results

    @api.model
    def _reverse_quantity_base_line_extra_tax_data(self, extra_tax_data):
        """ Reverse all sign in extra_tax_data using the quantity.

        [!] Only added python-side.

        :param extra_tax_data: The manual taxes data stored on records.
        :return: The extra_tax_data but reversed.
        """
        if not extra_tax_data:
            return None

        new_extra_tax_data = copy.deepcopy(extra_tax_data)
        for field in ('quantity', 'manual_total_excluded_currency', 'manual_total_excluded'):
            if new_extra_tax_data.get(field):
                new_extra_tax_data[field] *= -1
        if new_extra_tax_data.get('manual_tax_amounts'):
            for current_manual_tax_amounts in new_extra_tax_data['manual_tax_amounts'].values():
                for suffix in ('_currency', ''):
                    for prefix in ('base', 'tax'):
                        field = f'{prefix}_amount{suffix}'
                        if current_manual_tax_amounts.get(field):
                            current_manual_tax_amounts[field] *= -1
        return new_extra_tax_data

    def _reverse_base_line_sign(self, base_line, field='quantity'):
        """ Reverse the sign of the quantity/price_unit plus all data in tax details.

        [!] Only added python-side.

        :param base_line: The base_line.
        :return: The base_line that is no longer a refund line.
        """
        if not base_line['is_refund']:
            return base_line

        new_base_line = {**base_line}
        if field == 'quantity':
            new_base_line['quantity'] = -base_line['quantity']
        else:  # field == 'price_unit'
            new_base_line['price_unit'] = -base_line['price_unit']
        tax_details = new_base_line['tax_details']
        new_tax_details = new_base_line['tax_details'] = {
            f'{prefix}{field}{suffix}': -tax_details[f'{prefix}{field}{suffix}']
            for prefix in ('raw_', '')
            for field in ('total_excluded', 'total_included')
            for suffix in ('_currency', '')
        }
        for suffix in ('_currency', ''):
            field = f'delta_total_excluded{suffix}'
            new_tax_details[field] = -tax_details[field]

        new_tax_details['taxes_data'] = new_taxes_data = []
        for tax_data in tax_details['taxes_data']:
            new_tax_data = {**tax_data}
            for prefix in ('raw_', ''):
                for suffix in ('_currency', ''):
                    for field in ('base_amount', 'tax_amount'):
                        field = f'{prefix}{field}{suffix}'
                        new_tax_data[field] = -tax_data[field]
            new_taxes_data.append(new_tax_data)

        return new_base_line

    @api.model
    def _turn_base_line_is_refund_flag_off(self, base_line):
        """ Reverse the sign of the quantity plus all data in tax details.

        [!] Only added python-side.

        :param base_line: The base_line.
        :return: The base_line that is no longer a refund line.
        """
        if not base_line['is_refund']:
            return base_line

        new_base_line = self._reverse_base_line_sign(base_line)
        new_base_line['is_refund'] = False
        return new_base_line

    @api.model
    def _turn_base_lines_is_refund_flag_off(self, base_lines):
        """ Reverse the sign of the quantity plus all data in tax details.

        [!] Only added python-side.

        :param base_lines: The base_lines.
        :return: The base_lines that is no longer a refund lines.
        """
        return [self._turn_base_line_is_refund_flag_off(base_line) for base_line in base_lines]

    @api.model
    def _get_base_line_field_value_from_record(self, record, field, extra_values, fallback, from_base_line=False):
        """ Helper to extract a default value for a record or something looking like a record.

        Suppose field is 'product_id' and fallback is 'self.env['product.product']'

        if record is an account.move.line, the returned product_id will be `record.product_id._origin`.
        if record is a dict, the returned product_id will be `record.get('product_id', fallback)`.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param record:          A record or a dict or a falsy value.
        :param field:           The name of the field to extract.
        :param extra_values:    The extra kwargs passed in addition of 'record'.
        :param fallback:        The value to return if not found in record or extra_values.
        :param from_base_line:  Indicate if the value has to be retrieved automatically from the base_line and not the record.
                                False by default.
        :return:                The field value corresponding to 'field'.
        """
        need_origin = isinstance(fallback, models.Model)
        if field in extra_values:
            value = extra_values[field] or fallback
        elif isinstance(record, models.Model) and field in record._fields and not from_base_line:
            value = record[field]
        elif isinstance(record, dict):
            value = record.get(field, fallback)
        else:
            value = fallback
        if need_origin:
            value = value._origin
        return value

    @api.model
    def _prepare_base_line_for_taxes_computation(self, record, **kwargs):
        """ Convert any representation of a business object ('record') into a base line being a python
        dictionary that will be used to use the generic helpers for the taxes computation.

        The whole method is designed to ease the conversion from a business record.
        For example, when passing either account.move.line, either sale.order.line or purchase.order.line,
        providing explicitely a 'product_id' in kwargs is not necessary since all those records already have
        an `product_id` field.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param record:  A representation of a business object a.k.a a record or a dictionary.
        :param kwargs:  The extra values to override some values that will be taken from the record.
        :return:        A dictionary representing a base line.
        """
        def load(field, fallback):
            return self._get_base_line_field_value_from_record(record, field, kwargs, fallback)

        currency = (
            load('currency_id', None)
            or load('company_currency_id', None)
            or load('company_id', self.env['res.company']).currency_id
            or self.env['res.currency']
        )

        base_line = {
            **kwargs,
            'record': record,
            'id': load('id', 0),

            # Basic fields:
            'product_id': load('product_id', self.env['product.product']),
            'product_uom_id': load('product_uom_id', self.env['uom.uom']),
            'tax_ids': load('tax_ids', self.env['account.tax']),
            'price_unit': load('price_unit', 0.0),
            'quantity': load('quantity', 0.0),
            'discount': load('discount', 0.0),
            'currency_id': currency,

            # The special_mode for the taxes computation:
            # - False for the normal behavior.
            # - total_included to force all taxes to be price included.
            # - total_excluded to force all taxes to be price excluded.
            'special_mode': kwargs.get('special_mode') or False,

            # The document_tax_mode for the taxes computation:
            # - False for non-document cases.
            # - tax_included to get price_unit including all taxes.
            # - tax_excluded to get price_unit excluding all taxes.
            'document_tax_mode': load('document_tax_mode', False),

            # A special typing of base line for some custom behavior:
            # - False for the normal behavior.
            # - early_payment if the base line represent an early payment in mixed mode.
            # - cash_rounding if the base line is a delta to round the business object for the cash rounding feature.
            # - non_deductible if the base line is used to compute non deductible amounts in bills.
            'special_type': kwargs.get('special_type') or False,

            # All computation are managing the foreign currency and the local one.
            # This is the rate to be applied when generating the tax details (see '_add_tax_details').
            'rate': load('rate', 1.0),

            # ===== Accounting stuff =====

            # The sign of the business object regarding its accounting balance.
            'sign': load('sign', 1.0),

            # If the document is a refund or not to know which repartition lines must be used.
            'is_refund': load('is_refund', False),

            # Extra fields for tax lines generation:
            'partner_id': load('partner_id', self.env['res.partner']),
            'account_id': load('account_id', self.env['account.account']),
            'analytic_distribution': load('analytic_distribution', None),
        }

        extra_tax_data = self._import_base_line_extra_tax_data(base_line, load('extra_tax_data', {}) or {})
        base_line.update({
            # Allow to split the computation of taxes on subset of lines. For example with a down payment of 300 on a sale order of 1000,
            # the last invoice will have an amount of 1000 - 300 = 700. However, the taxes should be computed in 2 subsets of lines:
            # - the original lines for a total of 1000.0
            # - the previous down payment lines for a total of -300.0
            'computation_key': kwargs.get('computation_key') or extra_tax_data.get('computation_key'),

            # For all computation that are inferring a base amount in order to reach a total you know in advance, you have to force some
            # base/tax amounts for the computation (E.g. down payment, combo products, global discounts etc).
            'manual_total_excluded_currency': kwargs.get('manual_total_excluded_currency') or extra_tax_data.get('manual_total_excluded_currency'),
            'manual_total_excluded': kwargs.get('manual_total_excluded') or extra_tax_data.get('manual_total_excluded'),
            'manual_tax_amounts': kwargs.get('manual_tax_amounts') or extra_tax_data.get('manual_tax_amounts'),
        })
        if 'price_unit' in extra_tax_data:
            base_line['price_unit'] = extra_tax_data['price_unit']

        # Propagate custom values.
        if record and isinstance(record, dict):
            for k, v in record.items():
                if k.startswith('_') and k not in base_line:
                    base_line[k] = v

        return base_line

    @api.model
    def _prepare_tax_line_for_taxes_computation(self, record, **kwargs):
        """ Convert any representation of an accounting tax line ('record') into a python
        dictionary that will be used to use by `_prepare_tax_lines` to detect which tax line
        could be updated, the ones to be created and the ones to be deleted.
        We can't use directly an account.move.line because this is also used by
        - expense (to create the journal entry)
        - the bank reconciliation widget
        All fields in this list are the same as the corresponding fields defined in account.move.line.

        The mechanism is the same as '_prepare_base_line_for_taxes_computation'.

        [!] Only added python-side.

        :param record:  A representation of a business object a.k.a a record or a dictionary.
        :param kwargs:  The extra values to override some values that will be taken from the record.
        :return:        A dictionary representing a tax line.
        """
        def load(field, fallback):
            return self._get_base_line_field_value_from_record(record, field, kwargs, fallback)

        currency = (
            load('currency_id', None)
            or load('company_currency_id', None)
            or load('company_id', self.env['res.company']).currency_id
            or self.env['res.currency']
        )

        return {
            **kwargs,
            'record': record,
            'id': load('id', 0),
            'tax_repartition_line_id': load('tax_repartition_line_id', self.env['account.tax.repartition.line']),
            'group_tax_id': load('group_tax_id', self.env['account.tax']),
            'tax_ids': load('tax_ids', self.env['account.tax']),
            'tax_tag_ids': load('tax_tag_ids', self.env['account.account.tag']),
            'currency_id': currency,
            'partner_id': load('partner_id', self.env['res.partner']),
            'account_id': load('account_id', self.env['account.account']),
            'analytic_distribution': load('analytic_distribution', None),
            'sign': load('sign', 1.0),
            'amount_currency': load('amount_currency', 0.0),
            'balance': load('balance', 0.0),
        }

    # -------------------------------------------------------------------------
    # ACCOUNTING TAX DETAILS
    # -------------------------------------------------------------------------

    @api.model
    def _add_accounting_data_to_base_line_tax_details(self, base_line, company, include_caba_tags=False):
        """ Add all informations about repartition lines to base_line['tax_details']['taxes_data'].

        Considering a single tax_data, this method adds 'tax_reps_data', being a list of python dictionaries containing:
            tax_rep:                The account.tax.repartition.line record.
            tax_amount_currency:    The tax amount expressed in foreign currency.
            tax_amount:             The tax amount expressed in local currency.
            account:                The accounting account record to consider for this tax repartition line.
            taxes:                  The taxes to be set on the tax line if the tax affects the base of subsequent taxes.
            tax_tags:               The tags for the tax report.
            grouping_key:           The grouping key used to generate this tax line.

        This method also adds 'tax_tag_ids' to the base line containing the tags for the tax report.

        [!] Only added python-side.

        :param base_line:               A base line generated by '_prepare_base_line_for_taxes_computation'.
        :param company:                 The company owning the base line.
        :param include_caba_tags:       Indicate if the cash basis tags need to be taken into account.
        """
        is_refund = base_line['is_refund']
        currency = base_line['currency_id']
        product = base_line['product_id']
        company_currency = company.currency_id
        if is_refund:
            repartition_lines_field = 'refund_repartition_line_ids'
        else:
            repartition_lines_field = 'invoice_repartition_line_ids'

        # Tags on the base line.
        taxes_data = base_line['tax_details']['taxes_data']
        base_line['tax_tag_ids'] = self.env['account.account.tag']
        product_tags = self.env['account.account.tag']
        if product:
            countries = {tax_data['tax'].country_id for tax_data in taxes_data}
            countries.add(False)
            product_tags = product.sudo().account_tag_ids
            base_line['tax_tag_ids'] |= product_tags

        for tax_data in taxes_data:
            tax = tax_data['tax']

            # Tags on the base line.
            if not tax_data['is_reverse_charge'] and (include_caba_tags or tax.tax_exigibility == 'on_invoice'):
                base_line['tax_tag_ids'] |= tax[repartition_lines_field].filtered(lambda x: x.repartition_type == 'base').tag_ids

            # Compute repartition lines amounts.
            if tax_data['is_reverse_charge']:
                tax_reps = tax[repartition_lines_field].filtered(lambda x: x.repartition_type == 'tax' and x.factor < 0.0)
                tax_rep_sign = -1.0
            else:
                tax_reps = tax[repartition_lines_field].filtered(lambda x: x.repartition_type == 'tax' and x.factor >= 0.0)
                tax_rep_sign = 1.0

            total_tax_rep_amounts = {
                'tax_amount_currency': 0.0,
                'tax_amount': 0.0,
            }
            tax_reps_data = tax_data['tax_reps_data'] = []
            for tax_rep in tax_reps:
                tax_amount_currency = tax_data.get('tax_amount_currency')

                if self.env.context.get('compute_all_use_raw_base_lines'):
                    tax_amount_currency = tax_data.get('raw_tax_amount_currency')

                tax_rep_data = {
                    'tax_rep': tax_rep,
                    'tax_amount_currency': currency.round(tax_amount_currency * tax_rep.factor * tax_rep_sign),
                    'tax_amount': company_currency.round(tax_data['tax_amount'] * tax_rep.factor * tax_rep_sign),
                    'account': tax_rep._get_aml_target_tax_account(force_caba_exigibility=include_caba_tags) or base_line['account_id'],
                }
                total_tax_rep_amounts['tax_amount_currency'] += tax_rep_data['tax_amount_currency']
                total_tax_rep_amounts['tax_amount'] += tax_rep_data['tax_amount']
                tax_reps_data.append(tax_rep_data)

            # Distribute the delta on the repartition lines.
            sorted_tax_reps_data = sorted(
                tax_reps_data,
                key=lambda tax_rep: (-abs(tax_rep['tax_amount_currency']), -abs(tax_rep['tax_amount'])),
            )
            for delta_suffix, delta_currency in (
                ('_currency', currency),
                ('', company_currency),
            ):
                field = f'tax_amount{delta_suffix}'
                tax_amount = tax_data.get(field)
                if self.env.context.get('compute_all_use_raw_base_lines'):
                    tax_amount = tax_data.get(f"raw_{field}")

                parts = self._distribute_delta(
                    tax_amount - total_tax_rep_amounts[field],
                    [tax_rep_data[field] for tax_rep_data in sorted_tax_reps_data],
                    rounding=delta_currency.rounding,
                )
                for tax_rep_data, part in zip(sorted_tax_reps_data, parts):
                    tax_rep_data[field] += part

        subsequent_tags_per_tax = defaultdict(lambda: self.env['account.account.tag'])
        for tax_data in reversed(taxes_data):
            tax = tax_data['tax']

            for tax_rep_data in tax_data['tax_reps_data']:
                tax_rep = tax_rep_data['tax_rep']

                # Compute subsequent taxes/tags.
                tax_rep_data['taxes'] = tax_data['taxes']
                tax_rep_data['tax_tags'] = product_tags
                if include_caba_tags or tax.tax_exigibility == 'on_invoice':
                    tax_rep_data['tax_tags'] |= tax_rep.tag_ids
                if tax.include_base_amount:
                    for other_tax, tags in subsequent_tags_per_tax.items():
                        if tax != other_tax:
                            tax_rep_data['tax_tags'] |= tags

                # Add the accounting grouping_key to create the tax lines.
                base_line_grouping_key = self._prepare_base_line_grouping_key(base_line)
                tax_rep_data['grouping_key'] = self._prepare_base_line_tax_repartition_grouping_key(
                    base_line,
                    base_line_grouping_key,
                    tax_data,
                    tax_rep_data,
                )

            if tax.is_base_affected:
                if include_caba_tags or tax.tax_exigibility == 'on_invoice':
                    subsequent_tags_per_tax[tax] |= tax[repartition_lines_field].filtered(lambda x: x.repartition_type == 'base').tag_ids

    @api.model
    def _add_accounting_data_in_base_lines_tax_details(self, base_lines, company, include_caba_tags=False):
        """ Shortcut to call '_add_accounting_data_to_base_line_tax_details' on multiple base lines at once.

        [!] Only added python-side.

        :param base_lines:          A list of base lines.
        :param company:             The company owning the base lines.
        :param include_caba_tags:   Indicate if the cash basis tags need to be taken into account.
        """
        for base_line in base_lines:
            self._add_accounting_data_to_base_line_tax_details(base_line, company, include_caba_tags=include_caba_tags)

    # -------------------------------------------------------------------------
    # AGGREGATOR OF TAX DETAILS
    # -------------------------------------------------------------------------

    @api.model
    def _aggregate_base_line_tax_details(self, base_line, grouping_function):
        """ Aggregate the tax details for a single line according a custom grouping function passed as parameter.
        This method is mainly use for EDI to report some data per line. Most of the time, having the amounts grouped
        by tax is not enough because some details should be excluded, aggregated together or just moved into a separated section
        having another grouping key.

        In case the base_line has no tax, the grouping_function is called with an empty tax_data to get the grouping key for the line.

        Don't forget to call '_add_tax_details' before calling this method.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_line:           A base line generated by '_prepare_base_line_for_taxes_computation'.
        :param grouping_function:   A function taking <base_line, tax_data> as parameter and returning anything
                                    that could be used as key in a dictionary.
                                    Note: you must never return None (explanation in the docstring above).
        :return: A mapping <grouping_key, amounts> where:
            grouping_key                is the grouping_key returned by the 'grouping_function' or 'None'.
            amounts                     is a dictionary containing:
                base_amount_currency:           The base amount of this grouping key expressed in foreign currency.
                base_amount:                    The base amount of this grouping key expressed in local currency.
                raw_base_amount_currency:       The base amount of this grouping key expressed in foreign currency before any rounding.
                raw_base_amount:                The base amount of this grouping key expressed in local currency before any rounding.
                target_base_amount_currency:    The same as 'raw_base_amount_currency' but considering the manual amounts.
                target_base_amount:             The same as 'raw_base_amount' but considering the manual amounts.
                tax_amount_currency:            The tax amount of this grouping key expressed in foreign currency.
                tax_amount:                     The tax amount of this grouping key expressed in local currency.
                raw_tax_amount_currency:        The tax amount of this grouping key expressed in foreign currency before any rounding.
                raw_tax_amount:                 The tax amount of this grouping key expressed in local currency before any rounding.
                target_tax_amount_currency:     The same as 'raw_tax_amount_currency' but considering the manual amounts.
                target_tax_amount:              The same as 'raw_tax_amount' but considering the manual amounts.
                total_excluded_currency:        The delta base amount for the base line involved in this grouping key expressed
                                                in foreign currency.
                total_excluded:                 The delta base amount for the base line involved in this grouping key expressed
                                                in local currency.
                raw_total_excluded_currency:    The delta base amount for the base line involved in this grouping key expressed
                                                in foreign currency before any rounding.
                raw_total_excluded:             The delta base amount for the base line involved in this grouping key expressed
                                                in local currency before any rounding.
                target_total_excluded_currency: The same as 'raw_total_excluded_currency' but considering the manual amounts.
                target_total_excluded:          The same as 'raw_total_excluded' but considering the manual amounts.
                taxes_data:                     The subset of base_line['tax_details']['taxes_data'] aggregated under this grouping_key.
        """
        values_per_grouping_key = {}
        tax_details = base_line['tax_details']
        taxes_data = tax_details['taxes_data']
        manual_tax_amounts = base_line['manual_tax_amounts']
        tax_amount_to_propagate = defaultdict(lambda: defaultdict(float))

        # If there are no taxes, we pass None to the grouping function.
        for tax_data in (taxes_data or [None]):
            current_manual_tax_amounts = manual_tax_amounts and tax_data and manual_tax_amounts.get(str(tax_data['tax'].id)) or {}

            grouping_key = grouping_function(base_line, tax_data)
            if isinstance(grouping_key, dict):
                grouping_key = frozendict(grouping_key)

            # Base amount.
            if grouping_key not in values_per_grouping_key:
                values = values_per_grouping_key[grouping_key] = {
                    'grouping_key': grouping_key,
                    'taxes_data': [],
                }
                for suffix in ('_currency', ''):
                    excluded_rounded_field = f'total_excluded{suffix}'
                    excluded_delta_field = f'delta_{excluded_rounded_field}'
                    excluded_raw_field = f'raw_{excluded_rounded_field}'
                    excluded_target_field = f'target_{excluded_rounded_field}'
                    excluded_manual_field = f'manual_{excluded_rounded_field}'
                    excluded_rounded_amount = tax_details[excluded_rounded_field] + tax_details[excluded_delta_field]
                    excluded_raw_amount = tax_details[excluded_raw_field]
                    if tax_data:
                        excluded_rounded_amount += tax_amount_to_propagate[tax_data['tax']][excluded_rounded_field]
                        excluded_raw_amount += tax_amount_to_propagate[tax_data['tax']][excluded_raw_field]
                    values[excluded_rounded_field] = excluded_rounded_amount
                    values[excluded_raw_field] = excluded_raw_amount
                    if base_line[excluded_manual_field] is not None:
                        excluded_target_amount = base_line[excluded_manual_field]
                    elif not suffix and base_line['manual_total_excluded_currency'] is not None:
                        excluded_target_amount = excluded_rounded_amount
                    else:
                        excluded_target_amount = excluded_raw_amount
                    values[excluded_target_field] = excluded_target_amount

                    tax_base_rounded_field = f'base_amount{suffix}'
                    tax_base_raw_field = f'raw_{tax_base_rounded_field}'
                    tax_base_target_field = f'target_{tax_base_rounded_field}'
                    if tax_data:
                        values[tax_base_rounded_field] = tax_data[tax_base_rounded_field]
                        values[tax_base_raw_field] = tax_data[tax_base_raw_field]
                        if tax_base_rounded_field in current_manual_tax_amounts:
                            values[tax_base_target_field] = current_manual_tax_amounts[tax_base_rounded_field]
                        elif not suffix and 'base_amount_currency' in current_manual_tax_amounts:
                            values[tax_base_target_field] = tax_data[tax_base_rounded_field]
                        else:
                            values[tax_base_target_field] = tax_data[tax_base_raw_field]
                    else:
                        values[tax_base_rounded_field] = excluded_rounded_amount
                        values[tax_base_raw_field] = excluded_raw_amount
                        values[tax_base_target_field] = excluded_target_amount

                    tax_rounded_field = f'tax_amount{suffix}'
                    tax_raw_field = f'raw_{tax_rounded_field}'
                    tax_target_field = f'target_{tax_rounded_field}'
                    values[tax_rounded_field] = 0.0
                    values[tax_raw_field] = 0.0
                    values[tax_target_field] = 0.0

            # Tax amount.
            if tax_data:
                # Compute the amount that should be propagated by tax
                for tax in tax_data['taxes']:
                    tax_amount_to_propagate[tax]['raw_total_excluded'] += tax_data['raw_tax_amount']
                    tax_amount_to_propagate[tax]['raw_total_excluded_currency'] += tax_data['raw_tax_amount_currency']
                    tax_amount_to_propagate[tax]['total_excluded'] += tax_data['tax_amount']
                    tax_amount_to_propagate[tax]['total_excluded_currency'] += tax_data['tax_amount_currency']

                reverse_charge_sign = -1 if tax_data['is_reverse_charge'] else 1
                values = values_per_grouping_key[grouping_key]
                for suffix in ('_currency', ''):
                    tax_rounded_field = f'tax_amount{suffix}'
                    tax_raw_field = f'raw_{tax_rounded_field}'
                    tax_target_field = f'target_{tax_rounded_field}'
                    values[tax_rounded_field] += tax_data[tax_rounded_field]
                    values[tax_raw_field] += tax_data[tax_raw_field]
                    if tax_rounded_field in current_manual_tax_amounts:
                        values[tax_target_field] += reverse_charge_sign * current_manual_tax_amounts[tax_rounded_field]
                    elif not suffix and 'tax_amount_currency' in current_manual_tax_amounts:
                        values[tax_target_field] = tax_data[tax_rounded_field]
                    else:
                        values[tax_target_field] += tax_data[tax_raw_field]
                values['taxes_data'].append(tax_data)

        return values_per_grouping_key

    @api.model
    def _aggregate_base_lines_tax_details(self, base_lines, grouping_function):
        """ Shortcut to call '_aggregate_base_line_tax_details' on multiple base lines at once.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines.
        :param grouping_function:   See '_aggregate_base_line_tax_details'.
        :return                     A list of tuple <base_line, results> that associates the result of
                                    '_aggregate_base_line_tax_details' for each base line independently.
        """
        return [
            (base_line, self._aggregate_base_line_tax_details(base_line, grouping_function))
            for base_line in base_lines
        ]

    @api.model
    def _aggregate_base_lines_aggregated_values(self, base_lines_aggregated_values):
        """ Aggregate the values returned by '_aggregate_base_lines_tax_details' for the whole document.
        Most of the time, in EDI, you have to report unrounded amounts for each base line first and then,
        you need to report all rounded amounts for the whole business document.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines_aggregated_values:    The result of '_aggregate_base_lines_tax_details'.
        :return: A mapping <grouping_key, amounts> where:
            grouping_key                is the grouping_key returned by the 'grouping_function' or 'None'.
            amounts                     is a dictionary containing:
                base_amount_currency:       The base amount of this grouping key expressed in foreign currency.
                base_amount:                The base amount of this grouping key expressed in local currency.
                raw_base_amount_currency:   The base amount of this grouping key expressed in foreign currency before any rounding.
                raw_base_amount:            The base amount of this grouping key expressed in local currency before any rounding.
                tax_amount_currency:        The tax amount of this grouping key expressed in foreign currency.
                tax_amount:                 The tax amount of this grouping key expressed in local currency.
                raw_tax_amount_currency:    The tax amount of this grouping key expressed in foreign currency before any rounding.
                raw_tax_amount:             The tax amount of this grouping key expressed in local currency before any rounding.
                total_excluded_currency:    The delta base amount for the base line involved in this grouping key expressed
                                            in foreign currency.
                total_excluded:             The delta base amount for the base line involved in this grouping key expressed
                                            in local currency.
                base_line_x_taxes_data:     A list of tuple <base_line, taxes_data> that associates for each base_line the
                                            subset of base_line['tax_details']['taxes_data'] aggregated under this grouping_key.
        """
        default_float_fields = set()
        for prefix in ('', 'raw_', 'target_'):
            for suffix in ('_currency', ''):
                for field in ('base_amount', 'tax_amount', 'total_excluded'):
                    default_float_fields.add(f'{prefix}{field}{suffix}')

        values_per_grouping_key = defaultdict(lambda: {
            **dict.fromkeys(default_float_fields, 0.0),
            'base_line_x_taxes_data': [],
        })
        for base_line, aggregated_values in base_lines_aggregated_values:
            for grouping_key, values in aggregated_values.items():
                agg_values = values_per_grouping_key[grouping_key]
                for field in default_float_fields:
                    agg_values[field] += values[field]
                agg_values['grouping_key'] = grouping_key
                agg_values['base_line_x_taxes_data'].append((base_line, values['taxes_data']))
        return values_per_grouping_key

    # -------------------------------------------------------------------------
    # TAX TOTALS SUMMARY
    # -------------------------------------------------------------------------

    @api.model
    def _get_tax_totals_summary(self, base_lines, currency, company, cash_rounding=None):
        """ Compute the tax totals details for the business documents.

        Don't forget to call '_add_tax_details' before calling this method.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param currency:            The tax totals is only available when all base lines share the same currency.
                                    Since the tax totals can be computed when there is no base line at all, a currency must be
                                    specified explicitely for that case.
        :param company:             The company owning the base lines.
        :param cash_rounding:       A optional account.cash.rounding object. When specified, the delta base amount added
                                    to perform the cash rounding is specified in the results.
        :return: A dictionary containing:
            currency_id:                            The id of the currency used.
            currency_pd:                            The currency rounding (to be used js-side by the widget).
            company_currency_id:                    The id of the company's currency used.
            company_currency_pd:                    The company's currency rounding (to be used js-side by the widget).
            has_tax_groups:                         Flag indicating if there is at least one involved tax group.
            same_tax_base:                          Flag indicating the base amount of all tax groups are the same and it's
                                                    redundant to display them.
            base_amount_currency:                   The untaxed amount expressed in foreign currency.
            base_amount:                            The untaxed amount expressed in local currency.
            tax_amount_currency:                    The tax amount expressed in foreign currency.
            tax_amount:                             The tax amount expressed in local currency.
            total_amount_currency:                  The total amount expressed in foreign currency.
            total_amount:                           The total amount expressed in local currency.
            cash_rounding_base_amount_currency:     The delta added by 'cash_rounding' expressed in foreign currency.
                                                    If there is no amount added, the key is not in the result.
            cash_rounding_base_amount:              The delta added by 'cash_rounding' expressed in local currency.
                                                    If there is no amount added, the key is not in the result.
            has_biggest_tax_cash_rounding:          Flag indicating the delta added by 'cash_rounding' has been added to the
                                                    tax group having the biggest tax amount.
                                                    If there is no amount added, the key is not in the result.
            subtotals:                              A list of subtotal (like "Untaxed Amount"), each one being a python dictionary
                                                    containing:
                base_amount_currency:                   The base amount expressed in foreign currency.
                base_amount:                            The base amount expressed in local currency.
                tax_amount_currency:                    The tax amount expressed in foreign currency.
                tax_amount:                             The tax amount expressed in local currency.
                tax_groups:                             A list of python dictionary, one for each tax group, containing:
                    id:                                     The id of the account.tax.group.
                    group_name:                             The name of the group.
                    group_label:                            The short label of the group to be displayed on POS receipt.
                    involved_tax_ids:                       A list of the tax ids aggregated in this tax group.
                    base_amount_currency:                   The base amount expressed in foreign currency.
                    base_amount:                            The base amount expressed in local currency.
                    tax_amount_currency:                    The tax amount expressed in foreign currency.
                    tax_amount:                             The tax amount expressed in local currency.
                    display_base_amount_currency:           The base amount to display expressed in foreign currency.
                                                            The flat base amount and the amount to be displayed are sometimes different
                                                            (e.g. division/fixed taxes).
                    display_base_amount:                    The base amount to display expressed in local currency.
                                                            The flat base amount and the amount to be displayed are sometimes different
                                                            (e.g. division/fixed taxes).
                    non_deductible_tax_amount_currency:     The tax delta added by 'non_deductible' expressed in foreign currency.
                                                            If there is no amount added, the key is not in the result.
                    non_deductible_tax_amount:              The tax delta added by 'non_deductible' expressed in local currency.
                                                            If there is no amount added, the key is not in the result.
        """
        tax_totals_summary = {
            'currency_id': currency.id,
            'currency_pd': currency.rounding,
            'company_currency_id': company.currency_id.id,
            'company_currency_pd': company.currency_id.rounding,
            'has_tax_groups': False,
            'subtotals': [],
            'base_amount_currency': 0.0,
            'base_amount': 0.0,
            'tax_amount_currency': 0.0,
            'tax_amount': 0.0,
        }

        # Global tax values.
        def global_grouping_function(base_line, tax_data):
            return True if tax_data else None

        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(base_lines, global_grouping_function)
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        for grouping_key, values in values_per_grouping_key.items():
            if grouping_key:
                tax_totals_summary['has_tax_groups'] = True
            tax_totals_summary['base_amount_currency'] += values['total_excluded_currency']
            tax_totals_summary['base_amount'] += values['total_excluded']
            tax_totals_summary['tax_amount_currency'] += values['tax_amount_currency']
            tax_totals_summary['tax_amount'] += values['tax_amount']

        # Tax groups.
        untaxed_amount_subtotal_label = self.env._("Untaxed Amount")
        subtotals = defaultdict(lambda: {
            'tax_groups': [],
            'tax_amount_currency': 0.0,
            'tax_amount': 0.0,
            'base_amount_currency': 0.0,
            'base_amount': 0.0,
        })

        def tax_group_grouping_function(base_line, tax_data):
            return tax_data['tax'].tax_group_id if tax_data else None

        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(base_lines, tax_group_grouping_function)
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        sorted_total_per_tax_group = sorted(
            [values for grouping_key, values in values_per_grouping_key.items() if grouping_key],
            key=lambda values: (values['grouping_key'].sequence, values['grouping_key'].id),
        )

        encountered_base_amounts = set()
        subtotals_order = {}
        for order, values in enumerate(sorted_total_per_tax_group):
            tax_group = values['grouping_key']

            # Get all involved taxes in the tax group.
            involved_taxes = self.env['account.tax']
            involved_price_include = set()
            for base_line, taxes_data in values['base_line_x_taxes_data']:
                for tax_data in taxes_data:
                    tax = tax_data['tax']
                    involved_taxes |= tax
                    involved_price_include.add(tax_data['price_include'])

            # Compute the display base amounts.
            if set(involved_taxes.mapped('amount_type')) == {'fixed'}:
                display_base_amount = False
                display_base_amount_currency = False
            elif set(involved_taxes.mapped('amount_type')) == {'division'} and involved_price_include == {True}:
                display_base_amount = 0.0
                display_base_amount_currency = 0.0
                for base_line, _taxes_data in values['base_line_x_taxes_data']:
                    tax_details = base_line['tax_details']
                    display_base_amount += (
                        tax_details['total_excluded']
                        + tax_details['delta_total_excluded']
                    )
                    display_base_amount_currency += (
                        tax_details['total_excluded_currency']
                        + tax_details['delta_total_excluded_currency']
                    )
                    for tax_data in tax_details['taxes_data']:
                        if tax_data['tax'].amount_type == 'division':
                            display_base_amount_currency += tax_data['tax_amount_currency']
                            display_base_amount += tax_data['tax_amount']
            else:
                display_base_amount = values['base_amount']
                display_base_amount_currency = values['base_amount_currency']

            if display_base_amount_currency is not False:
                encountered_base_amounts.add(float_repr(display_base_amount_currency, currency.decimal_places))

            # Order of the subtotals.
            preceding_subtotal = tax_group.preceding_subtotal or untaxed_amount_subtotal_label
            if preceding_subtotal not in subtotals_order:
                subtotals_order[preceding_subtotal] = order

            subtotals[preceding_subtotal]['tax_groups'].append({
                'id': tax_group.id,
                'involved_tax_ids': involved_taxes.ids,
                'tax_amount_currency': values['tax_amount_currency'],
                'tax_amount': values['tax_amount'],
                'base_amount_currency': values['base_amount_currency'],
                'base_amount': values['base_amount'],
                'display_base_amount_currency': display_base_amount_currency,
                'display_base_amount': display_base_amount,
                'group_name': tax_group.name,
                'group_label': tax_group.pos_receipt_label,
            })

        # Subtotals.
        if not subtotals:
            subtotals[untaxed_amount_subtotal_label]

        ordered_subtotals = sorted(subtotals.items(), key=lambda item: subtotals_order.get(item[0], 0))
        accumulated_tax_amount_currency = 0.0
        accumulated_tax_amount = 0.0
        for subtotal_label, subtotal in ordered_subtotals:
            subtotal['name'] = subtotal_label
            subtotal['base_amount_currency'] = tax_totals_summary['base_amount_currency'] + accumulated_tax_amount_currency
            subtotal['base_amount'] = tax_totals_summary['base_amount'] + accumulated_tax_amount
            for tax_group in subtotal['tax_groups']:
                subtotal['tax_amount_currency'] += tax_group['tax_amount_currency']
                subtotal['tax_amount'] += tax_group['tax_amount']
                accumulated_tax_amount_currency += tax_group['tax_amount_currency']
                accumulated_tax_amount += tax_group['tax_amount']
            tax_totals_summary['subtotals'].append(subtotal)

        # Cash rounding
        cash_rounding_lines = [base_line for base_line in base_lines if base_line['special_type'] == 'cash_rounding']
        if cash_rounding_lines:
            tax_totals_summary['cash_rounding_base_amount_currency'] = 0.0
            tax_totals_summary['cash_rounding_base_amount'] = 0.0
            for base_line in cash_rounding_lines:
                tax_details = base_line['tax_details']
                tax_totals_summary['cash_rounding_base_amount_currency'] += tax_details['total_excluded_currency']
                tax_totals_summary['cash_rounding_base_amount'] += tax_details['total_excluded']
        elif cash_rounding:
            strategy = cash_rounding.strategy
            cash_rounding_pd = cash_rounding.rounding
            cash_rounding_method = cash_rounding.rounding_method
            # Round first so cash rounding doesn't inflate a sub-unit float residue.
            total_amount_currency = currency.round(tax_totals_summary['base_amount_currency'] + tax_totals_summary['tax_amount_currency'])
            total_amount = company.currency_id.round(tax_totals_summary['base_amount'] + tax_totals_summary['tax_amount'])
            expected_total_amount_currency = float_round(
                total_amount_currency,
                precision_rounding=cash_rounding_pd,
                rounding_method=cash_rounding_method,
            )
            cash_rounding_base_amount_currency = expected_total_amount_currency - total_amount_currency
            rate = abs(total_amount_currency / total_amount) if total_amount else 0.0
            cash_rounding_base_amount = company.currency_id.round(cash_rounding_base_amount_currency / rate) if rate else 0.0
            if not currency.is_zero(cash_rounding_base_amount_currency):
                if strategy == 'add_invoice_line':
                    tax_totals_summary['cash_rounding_base_amount_currency'] = cash_rounding_base_amount_currency
                    tax_totals_summary['cash_rounding_base_amount'] = cash_rounding_base_amount
                    tax_totals_summary['base_amount_currency'] += cash_rounding_base_amount_currency
                    tax_totals_summary['base_amount'] += cash_rounding_base_amount
                    subtotals[untaxed_amount_subtotal_label]['base_amount_currency'] += cash_rounding_base_amount_currency
                    subtotals[untaxed_amount_subtotal_label]['base_amount'] += cash_rounding_base_amount
                elif strategy == 'biggest_tax':
                    all_subtotal_tax_group = [
                        (subtotal, tax_group)
                        for subtotal in tax_totals_summary['subtotals']
                        for tax_group in subtotal['tax_groups']
                    ]

                    if all_subtotal_tax_group:
                        max_subtotal, max_tax_group = max(
                            all_subtotal_tax_group,
                            key=lambda item: item[1]['tax_amount_currency'],
                        )
                        max_tax_group['tax_amount_currency'] += cash_rounding_base_amount_currency
                        max_tax_group['tax_amount'] += cash_rounding_base_amount
                        max_subtotal['tax_amount_currency'] += cash_rounding_base_amount_currency
                        max_subtotal['tax_amount'] += cash_rounding_base_amount
                        tax_totals_summary['tax_amount_currency'] += cash_rounding_base_amount_currency
                        tax_totals_summary['tax_amount'] += cash_rounding_base_amount
                        tax_totals_summary['has_biggest_tax_cash_rounding'] = True
                    else:
                        # Failed to apply the cash rounding since there is no tax.
                        cash_rounding_base_amount_currency = 0.0
                        cash_rounding_base_amount = 0.0

        # Subtract the cash rounding from the untaxed amounts.
        cash_rounding_base_amount_currency = tax_totals_summary.get('cash_rounding_base_amount_currency', 0.0)
        cash_rounding_base_amount = tax_totals_summary.get('cash_rounding_base_amount', 0.0)
        tax_totals_summary['base_amount_currency'] -= cash_rounding_base_amount_currency
        tax_totals_summary['base_amount'] -= cash_rounding_base_amount
        for subtotal in tax_totals_summary['subtotals']:
            subtotal['base_amount_currency'] -= cash_rounding_base_amount_currency
            subtotal['base_amount'] -= cash_rounding_base_amount
        encountered_base_amounts.add(float_repr(tax_totals_summary['base_amount_currency'], currency.decimal_places))
        tax_totals_summary['same_tax_base'] = len(encountered_base_amounts) == 1

        # Non deductible lines (this part is not implemented in the JS-part of the tax total summary computation)
        taxed_non_deductible_lines = [
            base_line
            for base_line in base_lines
            if base_line['special_type'] == 'non_deductible'
            and base_line['tax_ids']
        ]
        if taxed_non_deductible_lines:
            base_lines_aggregated_values = self._aggregate_base_lines_tax_details(taxed_non_deductible_lines, tax_group_grouping_function)
            values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
            for subtotal in tax_totals_summary['subtotals']:
                for tax_group in subtotal['tax_groups']:
                    tax_values = values_per_grouping_key[self.env['account.tax.group'].browse(tax_group['id'])]
                    tax_group['non_deductible_tax_amount'] = tax_values['tax_amount']
                    tax_group['non_deductible_tax_amount_currency'] = tax_values['tax_amount_currency']

                    tax_group['tax_amount'] -= tax_values['tax_amount']
                    tax_group['tax_amount_currency'] -= tax_values['tax_amount_currency']
                    tax_group['base_amount'] -= tax_values['base_amount']
                    tax_group['base_amount_currency'] -= tax_values['base_amount_currency']

                    subtotal['tax_amount'] -= tax_values['tax_amount']
                    subtotal['tax_amount_currency'] -= tax_values['tax_amount_currency']

                    tax_totals_summary['tax_amount'] -= tax_values['tax_amount']
                    tax_totals_summary['tax_amount_currency'] -= tax_values['tax_amount_currency']

        # Total amount.
        tax_totals_summary['total_amount_currency'] = \
            tax_totals_summary['base_amount_currency'] + tax_totals_summary['tax_amount_currency'] + cash_rounding_base_amount_currency
        tax_totals_summary['total_amount'] = \
            tax_totals_summary['base_amount'] + tax_totals_summary['tax_amount'] + cash_rounding_base_amount

        return tax_totals_summary

    @api.model
    def _exclude_tax_groups_from_tax_totals_summary(self, tax_totals, ids_to_exclude):
        """ Helper to post-process the tax totals and wrap some tax groups into the base amount.
        It's used in some localizations to exclude some taxes from the details.

        [!] Only added python-side.

        :param tax_totals:          The tax totals generated by '_get_tax_totals_summary'.
        :param ids_to_exclude:      The ids of the tax groups to exclude.
        :return:                    A new tax totals without the excluded ids.
        """
        tax_totals = copy.deepcopy(tax_totals)
        ids_to_exclude = set(ids_to_exclude)

        subtotals = []
        for subtotal in tax_totals['subtotals']:
            tax_groups = []
            for tax_group in subtotal['tax_groups']:
                if tax_group['id'] in ids_to_exclude:
                    subtotal['base_amount_currency'] += tax_group['tax_amount_currency']
                    subtotal['base_amount'] += tax_group['tax_amount']
                    subtotal['tax_amount_currency'] -= tax_group['tax_amount_currency']
                    subtotal['tax_amount'] -= tax_group['tax_amount']
                    tax_totals['base_amount_currency'] += tax_group['tax_amount_currency']
                    tax_totals['base_amount'] += tax_group['tax_amount']
                    tax_totals['tax_amount_currency'] -= tax_group['tax_amount_currency']
                    tax_totals['tax_amount'] -= tax_group['tax_amount']
                else:
                    tax_groups.append(tax_group)

            if tax_groups:
                subtotal['tax_groups'] = tax_groups
                subtotals.append(subtotal)

        tax_totals['subtotals'] = subtotals
        return tax_totals

    # -------------------------------------------------------------------------
    # TAX LINES GENERATION
    # -------------------------------------------------------------------------

    @api.model
    def _prepare_base_line_grouping_key(self, base_line):
        """ Used by '_prepare_tax_lines' to build the accounting grouping key to generate the tax lines.
        This method takes all relevant fields from the base line that will be used to build the grouping_key.

        [!] Only added python-side.

        :param base_line: A base line generated by '_prepare_base_line_for_taxes_computation'.
        :return: The grouping key to generate the tax line for a single base line.
        """
        return {
            'partner_id': base_line['partner_id'].id,
            'currency_id': base_line['currency_id'].id,
            'analytic_distribution': base_line['analytic_distribution'],
            'account_id': base_line['account_id'].id,
            'tax_ids': [Command.set(base_line['tax_ids'].ids)],
        }

    @api.model
    def _prepare_base_line_tax_repartition_grouping_key(self, base_line, base_line_grouping_key, tax_data, tax_rep_data):
        """ Used by '_prepare_tax_lines' to build the accounting grouping key to generate the tax lines.
        This method adds all relevant fields from a single tax data to the grouping key.

        [!] Only added python-side.

        :param base_line:               A base line generated by '_prepare_base_line_for_taxes_computation'.
        :param base_line_grouping_key:  The grouping key created by '_prepare_base_line_grouping_key'.
        :param tax_data:                One of the tax data in base_line['tax_details']['taxes_data'].
        :param tax_rep_data:            One of the tax repartition data in tax_data['tax_reps_data'].
        :return: The grouping key to generate the tax line for tax repartition line.
        """
        tax = tax_data['tax']
        tax_rep = tax_rep_data['tax_rep']
        return {
            **base_line_grouping_key,
            'tax_repartition_line_id': tax_rep.id,
            'partner_id': base_line['partner_id'].id,
            'currency_id': base_line['currency_id'].id,
            'group_tax_id': tax_data['group'].id,
            'analytic_distribution': (
                base_line_grouping_key['analytic_distribution']
                if tax.analytic or not tax_rep.use_in_tax_closing
                else False
            ),
            'account_id': tax_rep_data['account'].id or base_line_grouping_key['account_id'],
            'tax_ids': [Command.set(tax_rep_data['taxes'].ids)],
            'tax_tag_ids': [Command.set(tax_rep_data['tax_tags'].ids)],
            '__keep_zero_line': False,
        }

    @api.model
    def _prepare_tax_line_repartition_grouping_key(self, tax_line):
        """ Used by '_prepare_tax_lines' to build the accounting grouping key to know if the tax line could be updated
        or not when recomputing the tax lines.
        Take care this method should remain consistent regarding the grouping key built from the base line.

        [!] Only added python-side.

        :param tax_line: A tax line generated by '_prepare_tax_line_for_taxes_computation'.
        :return: The grouping key for the tax line passed as parameter.
        """
        return {
            'tax_repartition_line_id': tax_line['tax_repartition_line_id'].id,
            'partner_id': tax_line['partner_id'].id,
            'currency_id': tax_line['currency_id'].id,
            'group_tax_id': tax_line['group_tax_id'].id,
            'analytic_distribution': tax_line['analytic_distribution'],
            'account_id': tax_line['account_id'].id,
            'tax_ids': [Command.set(tax_line['tax_ids'].ids)],
            'tax_tag_ids': [Command.set(tax_line['tax_tag_ids'].ids)],
        }

    @api.model
    def _prepare_tax_lines(self, base_lines, company, tax_lines=None):
        """ Prepare the tax journal items for the base lines.

        After calling '_add_tax_details', the tax details is there on base lines.
        After calling '_add_accounting_data_in_base_lines_tax_details', each tax_data in the tax details
        contains all accounting informations about the repartition lines.

        When calling this method, all 'tax_reps_data' in each 'tax_data' will be aggregated all together
        and rounded. The total tax amount will not change whatever the number of involved accounting
        grouping keys.
        The 'sign' value in base lines is very important for this method because that key decide the sign
        of the 'amount_currency'/'balance' of the base lines/tax lines to be updated/created.

        Don't forget to call '_add_tax_details' and '_add_accounting_data_in_base_lines_tax_details'
        before calling this method.

        [!] Only added python-side.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company owning the base lines.
        :param tax_lines:           A optional list of base lines generated using the '_prepare_tax_line_for_taxes_computation'
                                    method. If specified, this method will indicate which tax lines must be deleted or updated instead
                                    of creating again all tax lines everytime.
        :return: The base amounts for base lines and the full diff about tax lines as a dictionary containing:
            tax_lines_to_add:       A list of values to be passed to account.move.line's create function.
            tax_lines_to_delete:    The list of tax lines to be removed.
            tax_lines_to_update:    A list of tuple <tax_line, grouping_key, amounts> where:
                tax_line                is the tax line to be updated,
                grouping_key            is the accounting grouping key matching the tax line and used to determine the tax line can be
                                        updated instead of created again,
                amounts                 is a dictionary containing the new values for 'tax_base_amount', 'amount_currency', 'balance'.
            base_lines_to_update:   A list of tuple <base_line, amounts> where:
                base_line               is the base line to be updated.
                amounts                 is a dictionary containing the new values for 'tax_tag_ids', 'amount_currency', 'balance'.
        """
        tax_lines_mapping = defaultdict(lambda: {
            'tax_base_amount': 0.0,
            'amount_currency': 0.0,
            'balance': 0.0,
        })

        base_lines_to_update = []
        for base_line in base_lines:
            sign = base_line['sign']
            tax_details = base_line['tax_details']
            base_lines_to_update.append((
                base_line,
                {
                    'tax_tag_ids': [Command.set(base_line['tax_tag_ids'].ids)],
                    'amount_currency': sign * (tax_details['total_excluded_currency'] + tax_details['delta_total_excluded_currency']),
                    'balance': sign * (tax_details['total_excluded'] + tax_details['delta_total_excluded']),
                },
            ))
            for tax_data in tax_details['taxes_data']:
                tax = tax_data['tax']
                for tax_rep_data in tax_data['tax_reps_data']:
                    grouping_key = frozendict(tax_rep_data['grouping_key'])
                    tax_line = tax_lines_mapping[grouping_key]
                    tax_line['name'] = base_line.get('manual_tax_line_name', tax.name)
                    tax_line['tax_base_amount'] += sign * tax_data['base_amount']
                    tax_line['amount_currency'] += sign * tax_rep_data['tax_amount_currency']
                    tax_line['balance'] += sign * tax_rep_data['tax_amount']

        # Remove tax lines having a zero amount.
        tax_lines_mapping = {
            frozendict({grouping_k: k[grouping_k] for grouping_k in k if not grouping_k.startswith('__')}): v
            for k, v in tax_lines_mapping.items()
            if (
                k['__keep_zero_line'] or (
                not self.env['res.currency'].browse(k['currency_id']).is_zero(v['amount_currency'])
                or not company.currency_id.is_zero(v['balance'])
            )
            )
        }

        # Compute 'tax_lines_to_update' / 'tax_lines_to_delete' / 'tax_lines_to_add'.
        tax_lines_to_update = []
        tax_lines_to_delete = []
        for tax_line in tax_lines or []:
            grouping_key = frozendict(self._prepare_tax_line_repartition_grouping_key(tax_line))
            if grouping_key in tax_lines_mapping and grouping_key not in tax_lines_to_update:
                amounts = tax_lines_mapping.pop(grouping_key)
                tax_lines_to_update.append((tax_line, grouping_key, amounts))
            else:
                tax_lines_to_delete.append(tax_line)
        tax_lines_to_add = [{**grouping_key, **values} for grouping_key, values in tax_lines_mapping.items()]

        return {
            'tax_lines_to_add': tax_lines_to_add,
            'tax_lines_to_delete': tax_lines_to_delete,
            'tax_lines_to_update': tax_lines_to_update,
            'base_lines_to_update': base_lines_to_update,
        }

    # -------------------------------------------------------------------------
    # MAPPING PRICE_UNIT
    # -------------------------------------------------------------------------

    @api.model
    def _adapt_price_unit_to_another_taxes(self, price_unit, product, original_taxes, new_taxes, product_uom=None, document_tax_mode=None, currency=None, company=None):
        """ From the price unit and taxes given as parameter, compute a new price unit corresponding to the
        new taxes.

        For example, from price_unit=106 and taxes=[6% tax-included], this method can compute a price_unit=121
        if new_taxes=[21% tax-included].

        The price_unit is only adapted when all taxes in 'original_taxes' are price-included even when
        'new_taxes' contains price-included taxes. This is made that way for the following example:

        Suppose a fiscal position B2C mapping 15% tax-excluded => 6% tax-included.
        If price_unit=100 with [15% tax-excluded], the price_unit is computed as 100 / 1.06 instead of becoming 106.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param price_unit:          The original price_unit.
        :param product:             The product.
        :param currency:            The currency of price_unit.
        :param company:             The company.
        :param original_taxes:      A recordset of taxes from where you come from.
        :param new_taxes:           A recordset of the taxes you are mapping the price unit to.
        :param product_uom:         The product uom.
        :param document_tax_mode:   The tax mode of the document.
        :return:                    The price_unit after mapping of taxes.
        """
        if original_taxes == new_taxes:
            return price_unit

        if not original_taxes:
            company = self.env.company
        else:
            company = original_taxes[0].company_id._accessible_branches()[:1] or original_taxes[0].company_id
        currency = currency or company.currency_id

        base_line = self._prepare_base_line_for_taxes_computation(
            record=None,
            price_unit=price_unit,
            quantity=1,
            product_id=product,
            product_uom_id=product_uom,
            currency_id=currency,
            tax_ids=original_taxes,
            document_tax_mode=document_tax_mode,
        )
        self._add_tax_details(
            base_lines=[base_line],
            company=company,
            rounding_method='round_globally',
        )
        tax_details = base_line['tax_details']
        if any(not tax_data['price_include'] for tax_data in tax_details['taxes_data']):
            return price_unit

        # Keep the untaxed amount and add the new price-included taxes to it.
        new_base_line = self._prepare_base_line_for_taxes_computation(
            record=base_line,
            price_unit=tax_details['raw_total_excluded_currency'],
            tax_ids=new_taxes,
            special_mode='total_excluded',
        )
        self._add_tax_details(
            base_lines=[new_base_line],
            company=company,
            rounding_method='round_globally',
        )
        new_tax_details = new_base_line['tax_details']
        return new_tax_details['raw_total_excluded_currency'] + sum(
            tax_data['raw_tax_amount_currency']
            for tax_data in new_tax_details['taxes_data']
            if tax_data['original_price_include']
        )

    # -------------------------------------------------------------------------
    # ADVANCED LINES MANIPULATION HELPERS
    # -------------------------------------------------------------------------

    def _can_be_discounted(self):
        """ Detect if a tax is affected by the discount.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :return: A boolean.
        """
        self.ensure_one()
        return self.amount_type not in ('fixed', 'code')

    @api.model
    def _merge_tax_details(self, tax_details_1, tax_details_2):
        """ Helper merging 2 tax details together coming from base lines.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param tax_details_1: First tax details.
        :param tax_details_2: Second tax details.
        :return: A new tax details combining the 2 passed as parameter.
        """
        results = {
            f'{prefix}{field}{suffix}': tax_details_1[f'{prefix}{field}{suffix}'] + tax_details_2[f'{prefix}{field}{suffix}']
            for prefix in ('raw_', '')
            for field in ('total_excluded', 'total_included')
            for suffix in ('_currency', '')
        }
        for suffix in ('_currency', ''):
            field = f'delta_total_excluded{suffix}'
            results[field] = tax_details_1[field] + tax_details_2[field]

        agg_taxes_data = {}
        for tax_details in (tax_details_1, tax_details_2):
            for tax_data in tax_details['taxes_data']:
                tax = tax_data['tax']
                if tax in agg_taxes_data:
                    agg_tax_data = agg_taxes_data[tax]
                    for prefix in ('raw_', ''):
                        for suffix in ('_currency', ''):
                            for field in ('base_amount', 'tax_amount'):
                                field_with_prefix = f'{prefix}{field}{suffix}'
                                agg_tax_data[field_with_prefix] += tax_data[field_with_prefix]
                else:
                    agg_taxes_data[tax] = dict(tax_data)
        results['taxes_data'] = list(agg_taxes_data.values())

        # In case there is some taxes that are in tax_details_1 but not on tax_details_2,
        # we have to shift manually the base amount. It happens with fixed taxes in which the base
        # is meaningless but still used in the computations.
        taxes_data_in_2 = {tax_data['tax'] for tax_data in tax_details_2['taxes_data']}
        not_discountable_taxes_data = {
            tax_data['tax']
            for tax_data in tax_details_1['taxes_data']
            if (
                tax_data['tax'] not in taxes_data_in_2
                and not tax_data['tax']._can_be_discounted()
            )
        }
        for tax_data in results['taxes_data']:
            if tax_data['tax'] in not_discountable_taxes_data:
                for suffix in ('_currency', ''):
                    for prefix in ('raw_', ''):
                        tax_data[f'{prefix}base_amount{suffix}'] += tax_details_2[f'{prefix}total_excluded{suffix}']
                    tax_data[f'base_amount{suffix}'] += tax_details_2[f'delta_total_excluded{suffix}']

        return results

    @api.model
    def _get_base_lines_total_excluded_amounts_grouping_key(self, base_line):
        """ Get the grouping key used to aggregate the untaxed amounts of the base lines
        (see '_get_base_lines_total_excluded_amounts').

        :param base_line:   A base line generated by '_prepare_base_line_for_taxes_computation'.
        :return:            A grouping key.
        """
        return {'currency': base_line['currency_id']}

    @api.model
    def _get_base_lines_total_excluded_amounts(self, base_lines, company):
        """ Aggregate the untaxed amounts of the base lines passed as parameter.

        :param base_lines:  A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:     The company owning the base lines.
        :return:            A mapping <grouping_key> => <values> (see '_get_base_lines_total_excluded_amounts_grouping_key') where
                            values is a dictionary containing:
            * base_lines:               The base lines having this grouping key.
            * total_excluded_currency:  The untaxed amount expressed in foreign currency.
            * total_excluded:           The untaxed amount expressed in company currency.
        """
        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(
            base_lines,
            lambda base_line, tax_data: self._get_base_lines_total_excluded_amounts_grouping_key(base_line)
        )
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        return {
            grouping_key: {
                'base_lines': [base_line for base_line, _taxes_data in values['base_line_x_taxes_data']],
                'total_excluded_currency': values['total_excluded_currency'],
                'total_excluded': values['total_excluded'],
            }
            for grouping_key, values in values_per_grouping_key.items()
        }

    @api.model
    def _ensure_base_lines_total_excluded_consistency(self, base_lines, company, expected_amounts_map):
        """ Spread the difference between the untaxed amounts of the base lines and the expected ones on the
        'delta_total_excluded[_currency]' of the base lines, proportionally to their raw untaxed amounts.

        :param base_lines:              A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:                 The company owning the base lines.
        :param expected_amounts_map:    The expected amounts as returned by '_get_base_lines_total_excluded_amounts'.
                                        The grouping keys missing in this mapping are left untouched.
        """
        current_amounts = self._get_base_lines_total_excluded_amounts(base_lines, company)
        for grouping_key, amounts in current_amounts.items():
            expected_amounts = expected_amounts_map.get(grouping_key)
            if not expected_amounts:
                continue

            tax_details_list = [base_line['tax_details'] for base_line in amounts['base_lines']]
            for suffix, currency in (('_currency', grouping_key['currency']), ('', company.currency_id)):
                field = f'total_excluded{suffix}'
                parts = self._distribute_delta(
                    expected_amounts[field] - amounts[field],
                    [tax_details[f'raw_{field}'] for tax_details in tax_details_list],
                    rounding=currency.rounding,
                )
                for tax_details, part in zip(tax_details_list, parts):
                    tax_details[f'delta_{field}'] += part

    @api.model
    def _get_base_lines_tax_amounts_grouping_key(self, base_line, tax_data):
        """ Get the grouping key used to aggregate the base and tax amounts of the base lines
        (see '_get_base_lines_tax_amounts').

        :param base_line:   A base line generated by '_prepare_base_line_for_taxes_computation'.
        :param tax_data:    One of the tax data of the base line or None.
        :return:            A grouping key or None to ignore the base line without tax.
        """
        if not tax_data:
            return None
        return {
            'currency': base_line['currency_id'],
            'tax': tax_data['tax'],
        }

    @api.model
    def _get_base_lines_tax_amounts(self, base_lines, company):
        """ Aggregate the base and tax amounts of the base lines passed as parameter per tax.

        :param base_lines:  A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:     The company owning the base lines.
        :return:            A mapping <grouping_key> => <values> (see '_get_base_lines_tax_amounts_grouping_key') where values
                            is a dictionary containing:
            * taxes_data:               The tax data having this grouping key.
            * base_amount_currency:     The base amount expressed in foreign currency.
            * base_amount:              The base amount expressed in company currency.
            * tax_amount_currency:      The tax amount expressed in foreign currency.
            * tax_amount:               The tax amount expressed in company currency.
        """
        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(
            base_lines,
            self._get_base_lines_tax_amounts_grouping_key,
        )
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        return {
            grouping_key: {
                'taxes_data': [
                    tax_data
                    for base_line, taxes_data in values['base_line_x_taxes_data']
                    for tax_data in taxes_data
                ],
                'tax_amount_currency': values['tax_amount_currency'],
                'tax_amount': values['tax_amount'],
                'base_amount_currency': values['base_amount_currency'],
                'base_amount': values['base_amount'],
            }
            for grouping_key, values in values_per_grouping_key.items()
            if grouping_key
        }

    @api.model
    def _ensure_base_lines_tax_amounts_consistency(self, base_lines, company, expected_amounts_map):
        """ Spread the difference between the base / tax amounts of the base lines and the expected ones on their tax data,
        proportionally to their raw amounts.

        :param base_lines:              A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:                 The company owning the base lines.
        :param expected_amounts_map:    The expected amounts as returned by '_get_base_lines_tax_amounts'.
                                        The grouping keys missing in this mapping are left untouched.
        """
        current_amounts = self._get_base_lines_tax_amounts(base_lines, company)
        for grouping_key, amounts in current_amounts.items():
            expected_amounts = expected_amounts_map.get(grouping_key)
            if not expected_amounts:
                continue

            taxes_data = amounts['taxes_data']
            for prefix in ('base', 'tax'):
                for suffix, currency in (('_currency', grouping_key['currency']), ('', company.currency_id)):
                    field = f'{prefix}_amount{suffix}'
                    parts = self._distribute_delta(
                        expected_amounts[field] - amounts[field],
                        [tax_data[f'raw_{field}'] for tax_data in taxes_data],
                        rounding=currency.rounding,
                    )
                    for tax_data, part in zip(taxes_data, parts):
                        tax_data[field] += part

    @api.model
    def _ensure_base_lines_consistency(self, base_lines, new_base_lines, company):
        """ Ensure the new base lines passed as parameter have exactly the same untaxed, base and tax amounts as the
        original ones. It is used when the base lines are transformed (split, aggregated, squashed...) to keep the totals.

        :param base_lines:      The original base lines having their tax details.
        :param new_base_lines:  The new base lines having their tax details, to be fixed in place.
        :param company:         The company owning the base lines.
        """
        self._ensure_base_lines_total_excluded_consistency(
            base_lines=new_base_lines,
            company=company,
            expected_amounts_map=self._get_base_lines_total_excluded_amounts(base_lines, company),
        )
        self._ensure_base_lines_tax_amounts_consistency(
            base_lines=new_base_lines,
            company=company,
            expected_amounts_map=self._get_base_lines_tax_amounts(base_lines, company),
        )

    @api.model
    def _fix_base_lines_tax_details_on_manual_tax_amounts(self, base_lines, company, filter_function=None):
        """ Store the tax details into manual_tax_amounts to fix the results.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:      A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:         The company owning the base lines.
        :param filter_function: An optional function taking <base_line, tax_data> as parameter and telling which tax will have
                                its amounts stored.
        """
        for base_line in base_lines:
            tax_details = base_line['tax_details']
            taxes_data = tax_details['taxes_data']

            base_line['manual_total_excluded_currency'] = (
                tax_details['total_excluded_currency']
                + tax_details['delta_total_excluded_currency']
            )
            base_line['manual_total_excluded'] = (
                tax_details['total_excluded']
                + tax_details['delta_total_excluded']
            )
            base_line['manual_tax_amounts'] = {}

            for tax_data in taxes_data:
                if tax_data['is_reverse_charge']:
                    continue
                tax = tax_data['tax']
                tax_id_str = str(tax.id)
                base_line['manual_tax_amounts'][tax_id_str] = {}
                if filter_function and not filter_function(base_line, tax_data):
                    continue

                base_line['manual_tax_amounts'][tax_id_str] = {
                    'tax_amount_currency': tax_data['tax_amount_currency'],
                    'tax_amount': tax_data['tax_amount'],
                    'base_amount_currency': tax_data['base_amount_currency'],
                    'base_amount': tax_data['base_amount'],
                }

        # The amounts will be stored in the manual amounts including the manual modifications that have been made on it
        # like when preparing the global discount / down payment lines.
        # The next time the taxes engine will be called, since some values are now forced, some values might be slightly different
        # than before. To keep the things consistent, we have to call the taxes again on it.
        self._add_tax_details(base_lines, company)

    @api.model
    def _fix_base_lines_price_unit_after_manual_tax_amounts(self, base_lines, company):
        """ Recompute the price unit of the base lines passed as parameter from their tax details, after the tax amounts
        have been fixed manually (see '_fix_base_lines_tax_details_on_manual_tax_amounts'), so the price unit stays consistent
        with the price-included tax amounts.

        :param base_lines:  A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:     The company owning the base lines.
        """
        for base_line in base_lines:
            base_line['price_unit'] = self._infer_new_price_unit_from_new_base(
                base_line=base_line,
                new_base=(
                    base_line['tax_details']['raw_total_excluded_currency']
                    + sum(
                        tax_data['tax_amount_currency']
                        for tax_data in base_line['tax_details']['taxes_data']
                        if tax_data['original_price_include']
                    )
                ),
            )

    @api.model
    def _reduce_base_lines_with_grouping_function(self, base_lines, company, grouping_function=None, aggregate_function=None, computation_key=None):
        """ Create the new base lines that will get the discount.
        Since they no longer contain fixed taxes, we can remove the quantity and aggregate them depending on
        the grouping_function passed as parameter.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          The base lines to be aggregated.
        :param grouping_function:   An optional function taking a base line as parameter and returning a grouping key
                                    being the way the base lines will be aggregated all together.
                                    By default, the base lines will be aggregated by taxes.
        :param aggregate_function:  An optional function taking the 2 base lines as parameter to be aggregated together.
        :param computation_key:     The computation_key to be set on the aggregated base_lines.
        :return:                    The base lines aggregated.
        """
        aggregated_base_lines = {}
        base_line_map = {}
        for base_line in base_lines:
            price_unit_after_discount = base_line['price_unit'] * (1 - (base_line['discount'] / 100.0))
            new_base_line = self._prepare_base_line_for_taxes_computation(
                base_line,
                price_unit=base_line['quantity'] * price_unit_after_discount,
                quantity=1.0,
                discount=0.0,
            )
            grouping_key = {'tax_ids': new_base_line['tax_ids']}
            if grouping_function:
                grouping_key.update(grouping_function(new_base_line))
            grouping_key = frozendict(grouping_key)

            target_base_line = base_line_map.get(grouping_key)
            if target_base_line:
                target_base_line['price_unit'] += new_base_line['price_unit']
                if aggregate_function:
                    aggregate_function(target_base_line, base_line)
            else:
                target_base_line = self._prepare_base_line_for_taxes_computation(
                    new_base_line,
                    **grouping_key,
                    computation_key=computation_key,
                )
                base_line_map[grouping_key] = target_base_line
                if aggregate_function:
                    aggregate_function(target_base_line, base_line)
            aggregated_base_lines.setdefault(grouping_key, []).append(base_line)

        # Remove zero lines.
        base_line_map = {
            grouping_key: base_line
            for grouping_key, base_line in base_line_map.items()
            if not base_line['currency_id'].is_zero(base_line['price_unit'])
        }

        new_base_lines = list(base_line_map.values())
        self._add_tax_details(new_base_lines, company)

        self._ensure_base_lines_consistency(
            base_lines=base_lines,
            new_base_lines=new_base_lines,
            company=company,
        )
        self._fix_base_lines_tax_details_on_manual_tax_amounts(
            base_lines=new_base_lines,
            company=company,
        )

        # Compute the analytic distribution for the new base line.
        # To do so, we have to aggregate the analytic distribution of each line that has been aggregated.
        # We need to take care about the negative lines but also of the negative distribution.
        # Suppose:
        # - line1 of 1000 having an analytic distribution of 100%
        # - line2 of -100 having an analytic distribution of 50%
        # After the aggregation, the result will be an analytic distribution of
        # ((1000 * 1) + (-100 * 0.5)) / (1000 - 100) = 1.055555556
        # In the special case the aggregated line total is 0, set analytic distribution to 100% by default
        # (could be anything since 100% of 0 or 50% of 0 is the same)
        for grouping_key, base_line in base_line_map.items():
            total_factor = 0.0
            analytic_distribution_to_aggregate = defaultdict(float)
            for aggregated_base_line in aggregated_base_lines[grouping_key]:
                amount = aggregated_base_line['tax_details']['raw_total_excluded_currency']
                total_factor += amount
                for account_id, distribution in (aggregated_base_line['analytic_distribution'] or {}).items():
                    analytic_distribution_to_aggregate[account_id] += distribution * amount / 100.0
            analytic_distribution = {}
            for account_id, amount in analytic_distribution_to_aggregate.items():
                analytic_distribution[account_id] = (amount * 100 / total_factor) if total_factor else 100.0
            base_line['analytic_distribution'] = analytic_distribution

        return new_base_lines

    @api.model
    def _infer_new_price_unit_from_new_base(self, base_line, new_base=None):
        """ Infer the price unit giving 'new_base' as raw untaxed amount for the base line passed as parameter,
        taking its discount and quantity into account.

        :param base_line:   A base line generated by '_prepare_base_line_for_taxes_computation' having its tax details.
        :param new_base:    The expected raw untaxed amount. By default, the current raw untaxed amount of the base line.
        :return:            The new price unit.
        """
        discount = base_line['discount']
        price_unit = base_line['price_unit']
        quantity = base_line['quantity']
        raw_total_excluded_currency = base_line['tax_details']['raw_total_excluded_currency']
        if new_base is None:
            new_base = raw_total_excluded_currency

        discount_factor = 1 - (discount / 100.0)
        if discount_factor:
            new_base /= discount_factor
            if quantity:
                new_base /= quantity
            return new_base
        else:
            if raw_total_excluded_currency:
                price_unit *= abs(new_base / raw_total_excluded_currency)
            return price_unit

    @api.model
    def _split_base_line(self, base_line, company, target_factors, populate_function=None):
        """ Split a base lines into multiple ones. When computing taxes, the results should be
        exactly the same with a single base_line or after the split.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_line:           A base line.
        :param company:             The company owning the base line.
        :param target_factors:      A list of dictionary containing at least 'factor' being the weight
                                    defining how much delta will be allocated to this factor.
        :param populate_function:   An optional method to change the parameter of '_prepare_base_line_for_taxes_computation'
                                    when creating the new base lines from the one passed as parameter. This method takes
                                    the same parameter as '_prepare_base_line_for_taxes_computation'.
        :return:                    A list of base lines.
        """
        total_factor = sum(abs(target_factor['factor']) for target_factor in target_factors)
        new_base_lines = []
        for target_factor in target_factors:
            norm_factor = (abs(target_factor['factor']) / total_factor) if total_factor else 0.0
            kwargs = {
                'price_unit': norm_factor * base_line['price_unit'],
            }
            if populate_function:
                populate_function(base_line, target_factor, kwargs)
            new_base_lines.append(self._prepare_base_line_for_taxes_computation(base_line, **kwargs))
        self._add_tax_details(new_base_lines, company)

        self._ensure_base_lines_consistency(
            base_lines=[base_line],
            new_base_lines=new_base_lines,
            company=company,
        )

        self._fix_base_lines_tax_details_on_manual_tax_amounts(new_base_lines, company)
        return new_base_lines

    @api.model
    def _reduce_base_lines_total_amount(
        self,
        base_lines,
        company,
        amount_type,
        amount,
        computation_key=None,
    ):
        """ Create new base lines representing a part of the base lines passed as parameter.

        The base lines are expected to share the same foreign currency.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param amount_type:         'fixed' or 'percent' indicating the type of the down payment.
        :param amount:              The amount of the down payment in case of 'fixed' amount_type. Otherwise, a percentage [0-100].
        :param computation_key:     The key that will be used to split the base lines to round the tax amounts.
        :return:                    A new list of base lines having total amounts exactly matching the expected 'amount'/'amount_type'.
        """
        if not base_lines:
            return []

        currency = base_lines[0]['currency_id']
        company_currency = company.currency_id

        total_excluded_amounts = self._get_base_lines_total_excluded_amounts(base_lines, company)
        tax_amounts = self._get_base_lines_tax_amounts(base_lines, company)
        total_amount_currency = currency.round(
            sum(amounts['total_excluded_currency'] for amounts in total_excluded_amounts.values())
            + sum(amounts['tax_amount_currency'] for amounts in tax_amounts.values())
        )
        total_amount = company_currency.round(
            sum(amounts['total_excluded'] for amounts in total_excluded_amounts.values())
            + sum(amounts['tax_amount'] for amounts in tax_amounts.values())
        )

        # Turn the 'amount_type' / 'amount' into the factor to apply on the base lines.
        if amount_type == 'fixed':
            factor = (amount / total_amount_currency) if total_amount_currency else 0.0
        else:  # if amount_type == 'percent':
            factor = amount / 100.0

        # Compute exactly the expected amounts for the new lines.
        expected_tax_amounts = {
            grouping_key: {
                'tax_amount_currency': currency.round(amounts['tax_amount_currency'] * factor),
                'tax_amount': company_currency.round(amounts['tax_amount'] * factor),
                'base_amount_currency': currency.round(amounts['base_amount_currency'] * factor),
                'base_amount': company_currency.round(amounts['base_amount'] * factor),
            }
            for grouping_key, amounts in tax_amounts.items()
        }
        expected_total_excluded_amounts = {
            grouping_key: {
                'total_excluded_currency': (
                    currency.round(total_amount_currency * factor)
                    - sum(amounts['tax_amount_currency'] for amounts in expected_tax_amounts.values())
                ),
                'total_excluded': (
                    company_currency.round(total_amount * factor)
                    - sum(amounts['tax_amount'] for amounts in expected_tax_amounts.values())
                ),
            }
            for grouping_key in total_excluded_amounts
        }

        # Create the new base_lines that should reach this total.
        new_base_lines = []
        for base_line in base_lines:
            new_base_lines.append(self._prepare_base_line_for_taxes_computation(
                base_line,
                price_unit=base_line['price_unit'] * factor,
                computation_key=computation_key,
            ))
        self._add_tax_details(new_base_lines, company)

        self._ensure_base_lines_total_excluded_consistency(
            base_lines=new_base_lines,
            company=company,
            expected_amounts_map=expected_total_excluded_amounts,
        )
        self._ensure_base_lines_tax_amounts_consistency(
            base_lines=new_base_lines,
            company=company,
            expected_amounts_map=expected_tax_amounts,
        )
        self._fix_base_lines_tax_details_on_manual_tax_amounts(new_base_lines, company)
        return new_base_lines

    @api.model
    def _reduce_base_lines_to_target_amount(
        self,
        base_lines,
        company,
        amount_type,
        amount,
        computation_key=None,
        grouping_function=None,
        aggregate_function=None,
    ):
        """

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param amount_type:         'fixed' or 'percent' indicating the type of the down payment.
        :param amount:              The amount of the down payment in case of 'fixed' amount_type. Otherwise, a percentage [0-100].
        :param computation_key:     The key that will be used to split the base lines to round the tax amounts.
        :param grouping_function:   An optional function taking a base line as parameter and returning a grouping key
                                    being the way the base lines will be aggregated all together.
                                    By default, the base lines will be aggregated by taxes.
        :param aggregate_function:  An optional function taking the 2 base lines as parameter to be aggregated together.
        :return:                    A new list of base lines having total amounts exactly matching the expected 'amount'/'amount_type'.
        """
        new_base_lines = self._reduce_base_lines_total_amount(
            base_lines,
            company,
            amount_type,
            amount,
            computation_key=computation_key,
        )

        return self._reduce_base_lines_with_grouping_function(
            base_lines=new_base_lines,
            company=company,
            grouping_function=grouping_function,
            aggregate_function=aggregate_function,
            computation_key=computation_key,
        )

    @api.model
    def _partition_base_lines_taxes(self, base_lines, partition_function):
        """ Partition the taxes of base lines passed as parameter.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:              The base lines.
        :param partition_function:      A function taking <base_line, tax_data> as parameter and returning
                                        True if the tax has to be kept or not.
        :return:                        A tuple <base_lines_partition_taxes, has_taxes_to_exclude> where
            * base_lines_partition_taxes:   A list of tuple <base_line, taxes_to_keep, taxes_to_exclude>
            * has_taxes_to_exclude:         A boolean indicating if at least one tax to exclude has been found.
        """
        has_taxes_to_exclude = False
        base_lines_partition_taxes = []
        for base_line in base_lines:
            tax_details = base_line['tax_details']
            taxes_data = tax_details['taxes_data']
            taxes_to_keep = self.env['account.tax']
            taxes_to_exclude = self.env['account.tax']
            for tax_data in taxes_data:
                if partition_function(base_line, tax_data):
                    taxes_to_keep += tax_data['tax']
                else:
                    taxes_to_exclude += tax_data['tax']
            if taxes_to_exclude:
                has_taxes_to_exclude = True
            base_lines_partition_taxes.append((base_line, taxes_to_keep, taxes_to_exclude))
        return base_lines_partition_taxes, has_taxes_to_exclude

    @api.model
    def _prepare_discountable_base_lines(self, base_lines, company, exclude_function=None):
        """ Prepare base lines on which we can compute all kind of discount.
        This method remove all part of base lines / taxes that are not eligible for a discount.
        Those taxes are given by the '_can_be_discounted' method giving False if not discountable.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param exclude_function:    An optional function taking a base line and a tax_data as parameter and returning
                                    a boolean indicating if the tax_data has to be exclude from the computation.
        :return:                    The base lines that are discountable.
        """
        def dispatch_exclude_function(base_line, tax_data):
            return not tax_data['tax']._can_be_discounted() or (exclude_function and exclude_function(base_line, tax_data))

        return self._dispatch_taxes_into_new_base_lines(base_lines, company, dispatch_exclude_function)

    # -------------------------------------------------------------------------
    # GLOBAL DISCOUNT
    # -------------------------------------------------------------------------

    @api.model
    def _prepare_global_discount_lines(
        self,
        base_lines,
        company,
        amount_type,
        amount,
        computation_key='global_discount',
        grouping_function=None,
    ):
        """ Prepare negative lines to be added representing a global discount.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param amount_type:         'fixed' or 'percent' indicating the type of the discount.
        :param amount:              The amount to be discounted in case of 'fixed' amount_type. Otherwise, a percentage [0-100].
        :param computation_key:     The key that will be used to split the base lines to round the tax amounts.
        :param grouping_function:   An optional function taking a base line as parameter and returning a grouping key
                                    being the way the base lines will be aggregated all together.
                                    By default, the base lines will be aggregated by taxes.
        :return:                    The negative base lines representing the global discount.
        """
        discountable_base_lines = self._prepare_discountable_base_lines(base_lines, company)
        new_base_lines = self._reduce_base_lines_total_amount(
            base_lines=discountable_base_lines,
            company=company,
            amount_type=amount_type,
            amount=-amount,
            computation_key=computation_key,
        )
        reduced_base_lines = self._reduce_base_lines_with_grouping_function(
            base_lines=new_base_lines,
            company=company,
            grouping_function=grouping_function,
            computation_key=computation_key,
        )
        self._fix_base_lines_price_unit_after_manual_tax_amounts(
            base_lines=reduced_base_lines,
            company=company,
        )
        return reduced_base_lines

    # -------------------------------------------------------------------------
    # DOWN PAYMENT
    # -------------------------------------------------------------------------

    @api.model
    def _prepare_base_lines_for_down_payment(
        self,
        base_lines,
        company,
        exclude_function=None,
    ):
        """ Prepare base lines on which we can compute down payments.
        This method wrap all part of base lines / taxes that are not eligible for a down payment into the base amount.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param exclude_function:    An optional function taking a base line and a tax_data as parameter and returning
                                    a boolean indicating if the tax_data has to be exclude from the computation.
        :return:                    The negative base lines representing the global discount.
        """
        def dispatch_exclude_function(base_line, tax_data):
            return not tax_data['tax']._can_be_discounted() or (exclude_function and exclude_function(base_line, tax_data))

        return self._dispatch_taxes_into_new_base_lines(base_lines, company, dispatch_exclude_function)

    @api.model
    def _prepare_down_payment_lines(
        self,
        base_lines,
        company,
        amount_type,
        amount,
        computation_key='down_payment',
        grouping_function=None,
    ):
        """ Prepare the base lines to be added representing a down payment.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param amount_type:         'fixed' or 'percent' indicating the type of the down payment.
        :param amount:              The amount of the down payment in case of 'fixed' amount_type. Otherwise, a percentage [0-100].
        :param computation_key:     The key that will be used to split the base lines to round the tax amounts.
        :param grouping_function:   An optional function taking a base line as parameter and returning a grouping key
                                    being the way the base lines will be aggregated all together.
                                    By default, the base lines will be aggregated by taxes.
        :return:                    The negative base lines representing the global discount.
        """
        base_lines_for_dp = self._prepare_base_lines_for_down_payment(base_lines, company)
        new_base_lines = self._reduce_base_lines_total_amount(
            base_lines=base_lines_for_dp,
            company=company,
            amount_type=amount_type,
            amount=amount,
            computation_key=computation_key,
        )
        reduced_base_lines = self._reduce_base_lines_with_grouping_function(
            base_lines=new_base_lines,
            company=company,
            grouping_function=grouping_function,
            computation_key=computation_key,
        )
        self._fix_base_lines_price_unit_after_manual_tax_amounts(
            base_lines=reduced_base_lines,
            company=company,
        )
        return reduced_base_lines

    # -------------------------------------------------------------------------
    # DISPATCHING OF LINES
    # -------------------------------------------------------------------------

    @api.model
    def _dispatch_taxes_into_new_base_lines(self, base_lines, company, exclude_function):
        """ Extract taxes from base lines and turn them into sub-base lines.

        [!] Mirror of the same method in account_tax.js.
        PLZ KEEP BOTH METHODS CONSISTENT WITH EACH OTHERS.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company of the base lines.
        :param exclude_function:    A function taking a base line and a tax_data as parameter and returning
                                    a boolean indicating if the tax_data has to be exclude or not.
        :return:                    The new base lines with some extra data that have been removed.
                                    The newly created base lines will be under the 'removed_taxes_data_base_lines' key.
        """
        def partition_function(base_line, tax_data):
            return not exclude_function(base_line, tax_data)

        base_lines_partition_taxes = self._partition_base_lines_taxes(base_lines, partition_function)[0]

        new_base_lines_list = [[] for _base_line in base_lines]
        to_process = [
            (index, base_line, taxes_to_exclude)
            for index, (base_line, taxes_to_keep, taxes_to_exclude) in enumerate(base_lines_partition_taxes)
        ]
        while to_process:
            index, base_line, taxes_to_exclude = to_process[0]
            to_process = to_process[1:]

            tax_details = base_line['tax_details']
            taxes_data = tax_details['taxes_data']

            # Get the index of the next 'tax_data' to exclude.
            next_split_index = None
            for i, tax_data in enumerate(taxes_data):
                if tax_data['tax'] in taxes_to_exclude:
                    next_split_index = i
                    break

            if next_split_index is None:
                new_base_lines_list[index].append(dict(base_line))
                continue

            common_taxes_data = taxes_data[:next_split_index]
            tax_data_to_remove = taxes_data[next_split_index]
            remaining_taxes_data = taxes_data[next_split_index + 1:]

            common_taxes = self.env['account.tax']
            for tax_data in common_taxes_data:
                common_taxes += tax_data['tax']
            remaining_taxes = self.env['account.tax']
            for tax_data in remaining_taxes_data:
                remaining_taxes += tax_data['tax']

            total_excluded_first_base_line = self._prepare_base_line_for_taxes_computation(
                base_line,
                price_unit=self._infer_new_price_unit_from_new_base(base_line),
                tax_ids=common_taxes + remaining_taxes,
                special_mode='total_excluded',
            )
            second_base_line_taxes = remaining_taxes.filtered(lambda tax: (
                tax._can_be_discounted()
                and tax in tax_data_to_remove['taxes']
            ))
            total_excluded_second_base_line = self._prepare_base_line_for_taxes_computation(
                base_line,
                price_unit=self._infer_new_price_unit_from_new_base(
                    base_line=base_line,
                    new_base=tax_data_to_remove['raw_tax_amount_currency'],
                ),
                tax_ids=second_base_line_taxes,
                special_mode='total_excluded',
            )
            new_base_lines = [total_excluded_first_base_line, total_excluded_second_base_line]
            self._add_tax_details(new_base_lines, company)

            first_base_line = self._prepare_base_line_for_taxes_computation(
                total_excluded_first_base_line,
                price_unit=self._infer_new_price_unit_from_new_base(
                    base_line=total_excluded_first_base_line,
                    new_base=(
                        total_excluded_first_base_line['tax_details']['raw_total_excluded_currency']
                        + sum(
                            tax_data['tax_amount_currency']
                            for tax_data in total_excluded_first_base_line['tax_details']['taxes_data']
                            if tax_data['original_price_include']
                        )
                    ),
                ),
                special_mode=base_line['special_mode'],
            )
            second_base_line = self._prepare_base_line_for_taxes_computation(
                total_excluded_second_base_line,
                price_unit=self._infer_new_price_unit_from_new_base(
                    base_line=total_excluded_second_base_line,
                    new_base=(
                        total_excluded_second_base_line['tax_details']['raw_total_excluded_currency']
                        + sum(
                            tax_data['tax_amount_currency']
                            for tax_data in total_excluded_second_base_line['tax_details']['taxes_data']
                            if tax_data['original_price_include']
                        )
                    ),
                ),
                special_mode=base_line['special_mode'],
                _removed_tax_data=tax_data_to_remove,
            )

            new_base_lines = [first_base_line, second_base_line]
            self._add_tax_details(new_base_lines, company)

            # Ensure consistency between amounts.
            expected_total_excluded_amounts_map = self._get_base_lines_total_excluded_amounts([base_line], company)
            values = expected_total_excluded_amounts_map[frozendict(self._get_base_lines_total_excluded_amounts_grouping_key(base_line))]
            values['total_excluded_currency'] += tax_data_to_remove['tax_amount_currency']
            values['total_excluded'] += tax_data_to_remove['tax_amount']
            self._ensure_base_lines_total_excluded_consistency(
                base_lines=new_base_lines,
                company=company,
                expected_amounts_map=expected_total_excluded_amounts_map,
            )

            expected_tax_amounts_map = self._get_base_lines_tax_amounts([base_line], company)
            self._ensure_base_lines_tax_amounts_consistency(
                base_lines=new_base_lines,
                company=company,
                expected_amounts_map=expected_tax_amounts_map,
            )
            self._fix_base_lines_tax_details_on_manual_tax_amounts(
                base_lines=new_base_lines,
                company=company,
            )

            to_process = [
                (index, first_base_line, taxes_to_exclude),
                (index, second_base_line, taxes_to_exclude),
            ] + to_process

        final_base_lines = []
        for new_base_lines in new_base_lines_list:
            new_base_lines[0]['removed_taxes_data_base_lines'] = new_base_lines[1:]
            final_base_lines.append(new_base_lines[0])

        return final_base_lines

    @api.model
    def _turn_removed_taxes_into_new_base_lines(self, base_lines, company, grouping_function=None, aggregate_function=None):
        """ Merge the sub 'removed_taxes_data_base_lines' generated by '_dispatch_taxes_into_new_base_lines'
        into the parent line.

        [!] Only added python-side.

        :param base_lines:          A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:             The company owning the base lines.
        :param grouping_function:   An optional function taking a base line as parameter and returning a grouping key
                                    being the way the base lines will be aggregated all together.
                                    By default, the base lines will be aggregated by taxes.
        :param aggregate_function:  An optional function taking the 2 base lines as parameter to be aggregated together.
        """
        extra_base_lines = []
        for base_line in base_lines:
            extra_base_lines += base_line['removed_taxes_data_base_lines']
        return self._reduce_base_lines_with_grouping_function(
            base_lines=extra_base_lines,
            company=company,
            grouping_function=grouping_function,
            aggregate_function=aggregate_function,
        )

    @api.model
    def _dispatch_global_discount_lines(self, base_lines, company):
        """ Dispatch the global discount lines present inside the base_lines passed as parameter across the others under the
        'discount_base_lines' key.

        [!] Only added python-side.

        :param base_lines:  A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:     The company owning the base lines.
        :return:            New base lines without any global discount but sub-lines added under the 'discount_base_lines' key.
        """
        # Dispatch lines.
        # First, we need to distinguish the mapping between the global discount lines and the others.
        # For now, we only dispatch base on taxes.
        new_base_lines = []
        discount_data_per_taxes = {}
        dispatched_neg_base_lines = []
        for base_line in base_lines:
            tax_details = base_line['tax_details']
            taxes_data = tax_details['taxes_data']

            # Get all the taxes flattened.
            taxes = self.env['account.tax']
            for gb_tax_data in taxes_data:
                taxes += gb_tax_data['tax']
            taxes = taxes.filtered(lambda tax: tax._can_be_discounted())

            discount_data = discount_data_per_taxes.setdefault(taxes, {
                'base_lines': [],
                'discount_base_lines': [],
            })

            new_base_line = {
                **base_line,
                'discount_base_lines': [],
            }

            if base_line['special_type'] == 'global_discount':
                discount_data['discount_base_lines'].append(new_base_line)
            elif not base_line['special_type']:
                # By default, we don't modify a special line.
                discount_data['base_lines'].append(new_base_line)
            new_base_lines.append(new_base_line)

        # Split the discount base line across the others.
        for discount_data in discount_data_per_taxes.values():
            discount_data['target_factors'] = [
                {
                    'base_line': base_line,
                    'factor': base_line['tax_details']['raw_total_excluded_currency'],
                }
                for base_line in discount_data['base_lines']
            ]
            if discount_data['target_factors']:
                dispatched_neg_base_lines += discount_data['discount_base_lines']
            else:
                continue

            for discount_base_line in discount_data['discount_base_lines']:
                splitted_base_lines = self._split_base_line(
                    base_line=discount_base_line,
                    company=company,
                    target_factors=discount_data['target_factors'],
                )
                for base_line, new_base_line in zip(discount_data['base_lines'], splitted_base_lines):
                    base_line['discount_base_lines'].append(new_base_line)
        return [x for x in new_base_lines if x not in dispatched_neg_base_lines]

    @api.model
    def _squash_global_discount_lines(self, base_lines, company):
        """ Merge the sub global discount base lines generated by '_dispatch_global_discount_lines'
        into the parent line.

        [!] Only added python-side.

        :param base_lines:  A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:     The company owning the base lines.
        """
        new_base_lines = []
        base_lines_with_discount_lines = []
        for base_line in base_lines:
            discount_base_lines = base_line['discount_base_lines']

            base_lines_with_discount_lines.append(base_line)
            base_lines_with_discount_lines += discount_base_lines

            if discount_base_lines:
                raw_gross_total_excluded_currency_before = self._get_gross_total_without_tax(base_line, company)
                raw_discount_amount_currency = self._get_discount_amount_without_tax(base_line, company, raw_gross_total_excluded_currency_before)
                if raw_gross_total_excluded_currency_before:
                    for discount_base_line in discount_base_lines:
                        raw_discount_amount_currency -= self._get_gross_total_without_tax(
                            discount_base_line,
                            company,
                        )

                    # We are squashing a line into an existing one. Let's keep most of the original values.
                    new_base_line = {
                        **base_line,
                        'discount': raw_discount_amount_currency * 100 / raw_gross_total_excluded_currency_before,
                        'manual_total_excluded_currency': None,
                        'manual_total_excluded': None,
                        'manual_tax_amounts': None,
                    }
                    new_base_lines.append(new_base_line)
                    continue

            new_base_lines.append(base_line)

        self._add_tax_details(new_base_lines, company)
        self._ensure_base_lines_consistency(
            base_lines=base_lines_with_discount_lines,
            new_base_lines=new_base_lines,
            company=company,
        )
        self._fix_base_lines_tax_details_on_manual_tax_amounts(
            base_lines=new_base_lines,
            company=company,
        )
        return new_base_lines

    @api.model
    def _dispatch_return_of_merchandise_lines(self, base_lines, company):
        """ Dispatch the return of merchandise lines present inside the base_lines passed as parameter across the others under the
        'return_of_merchandise_base_lines' key.
        What we call a return of merchandise is when the negative line matches exactly the parent line but has a negative quantity.
        So if you have 2 base lines, one with a quantity of 3 and the other with a quantity of -1, this method tries to reduce the
        quantity instead of considering the negative lines as a discount.

        [!] Only added python-side.

        :param base_lines:  A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:     The company owning the base lines.
        :return:            New base lines without any return of merchandise but sub-lines added under the 'return_of_merchandise_base_lines' key.
        """
        new_base_lines = []
        mapping = defaultdict(lambda: {
            '+': [],
            '-': [],
        })
        dispatched_neg_base_lines = []
        for base_line in base_lines:
            new_base_line = {
                **base_line,
                'return_of_merchandise_base_lines': [],
            }
            new_base_lines.append(new_base_line)

            if not base_line['product_id'] or not base_line['quantity']:
                continue

            key = frozendict({
                'tax_ids': base_line['tax_ids'].ids,
                'product': base_line['product_id'].id,
                'price_unit': base_line['price_unit'],
                'discount': base_line['discount'],
            })

            is_negative = base_line['tax_details']['raw_total_excluded_currency'] < 0.0
            mapping[key]['-' if is_negative else '+'].append(new_base_line)

        for signed_base_lines in mapping.values():
            plus_base_lines = sorted(signed_base_lines['+'], key=lambda base_line: -base_line['quantity'])
            iter_plus_base_lines = iter(plus_base_lines)
            neg_base_lines = sorted(signed_base_lines['-'], key=lambda base_line: base_line['quantity'])
            iter_neg_base_lines = iter(neg_base_lines)
            plus_base_line = None
            plus_base_line_quantity = None
            neg_base_line = None
            neg_base_line_quantity = None
            target_factors_per_neg_base_line = []
            target_factors = None
            while True:

                if not neg_base_line or not neg_base_line_quantity:
                    neg_base_line = next(iter_neg_base_lines, None)
                    if neg_base_line:
                        neg_base_line_quantity = abs(neg_base_line['quantity'])
                        target_factors = []
                        target_factors_per_neg_base_line.append(target_factors)
                    else:
                        break

                if not plus_base_line or not plus_base_line_quantity:
                    plus_base_line = next(iter_plus_base_lines, None)
                    if plus_base_line:
                        if plus_base_line['special_type']:
                            # By default, we don't modify a special line.
                            continue
                        plus_base_line_quantity = abs(plus_base_line['quantity'])
                    else:
                        break

                quantity_to_dispatch = min(neg_base_line_quantity, plus_base_line_quantity)
                target_factors.append({
                    'factor': quantity_to_dispatch / abs(neg_base_line['quantity']),
                    'quantity_to_dispatch': quantity_to_dispatch,
                    'plus_base_line': plus_base_line,
                    'quantity': -quantity_to_dispatch,
                })
                plus_base_line_quantity -= quantity_to_dispatch
                neg_base_line_quantity -= quantity_to_dispatch

            def populate_function(base_line, target_factor, kwargs):
                kwargs['price_unit'] = base_line['price_unit']
                kwargs['quantity'] = -target_factor['quantity_to_dispatch']

            for target_factors, neg_base_line in zip(target_factors_per_neg_base_line, neg_base_lines):
                if not target_factors:
                    continue

                dispatched_neg_base_lines.append(neg_base_line)
                splitted_base_lines = self._split_base_line(
                    base_line=neg_base_line,
                    company=company,
                    target_factors=target_factors,
                    populate_function=populate_function,
                )
                for target_factor, new_base_line in zip(target_factors, splitted_base_lines):
                    target_factor['plus_base_line']['return_of_merchandise_base_lines'].append(new_base_line)

        return [x for x in new_base_lines if x not in dispatched_neg_base_lines]

    @api.model
    def _squash_return_of_merchandise_lines(self, base_lines, company):
        """ Merge the sub return of merchandise base lines generated by '_dispatch_return_of_merchandise_lines'
        into the parent line.

        [!] Only added python-side.

        :param base_lines:  A list of base lines generated using the '_prepare_base_line_for_taxes_computation' method.
        :param company:     The company owning the base lines.
        """
        new_base_lines = []
        base_lines_with_return_lines = []
        for base_line in base_lines:
            return_of_merchandise_base_lines = base_line['return_of_merchandise_base_lines']

            base_lines_with_return_lines.append(base_line)
            base_lines_with_return_lines += return_of_merchandise_base_lines

            # We are squashing a line into an existing one. Let's keep most of the original values.
            new_base_line = {
                **base_line,
                'quantity': base_line['quantity'] + sum(
                    sub_base_line['quantity']
                    for sub_base_line in return_of_merchandise_base_lines
                ),
                'manual_total_excluded_currency': None,
                'manual_total_excluded': None,
                'manual_tax_amounts': None,
            }
            new_base_lines.append(new_base_line)

        self._add_tax_details(new_base_lines, company)
        self._ensure_base_lines_consistency(
            base_lines=base_lines_with_return_lines,
            new_base_lines=new_base_lines,
            company=company,
        )
        self._fix_base_lines_tax_details_on_manual_tax_amounts(
            base_lines=new_base_lines,
            company=company,
        )
        return new_base_lines

    # -------------------------------------------------------------------------
    # EDI HELPERS
    # -------------------------------------------------------------------------

    @api.model
    def _round_raw_total_excluded(
        self,
        base_lines,
        company,
        precision_digits=6,
        apply_strict_tolerance=False,
        in_foreign_currency=True,
    ):
        """ Round 'raw_total_excluded[_currency]' according 'precision_digits'.

        :param base_lines:              A list of python dictionaries created using the '_prepare_base_line_for_taxes_computation' method.
        :param company:                 The company owning the base lines.
        :param precision_digits:        The precision to be used to round.
        :param apply_strict_tolerance:  A flag ensuring a strict equality between rounded and raw amounts such as
                                            ROUND(SUM(raw_total_excluded FOREACH base_line), precision_digits)
                                            and SUM(total_excluded FOREACH base_line)
                                        If specified, the difference will be spread into the raw amounts to satisfy the equality.
        :param in_foreign_currency:     True if to be applied on amounts expressed in foreign currency,
                                        False for amounts expressed in company currency.
        """
        if not base_lines:
            return

        suffix_currency = base_lines[0]['currency_id'] if in_foreign_currency else company.currency_id
        suffix = '_currency' if in_foreign_currency else ''
        raw_field = f'raw_total_excluded{suffix}'

        for base_line in base_lines:
            tax_details = base_line['tax_details']
            tax_details[raw_field] = float_round(tax_details[raw_field], precision_digits=precision_digits)

        # Tolerance.
        if not apply_strict_tolerance:
            return

        def grouping_function(base_line, tax_data):
            return True

        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(base_lines, grouping_function)
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        expected_total_excluded = sum(
            values[f'total_excluded{suffix}']
            for values in values_per_grouping_key.values()
        )
        current_raw_total_excluded = sum(
            base_line['tax_details'][raw_field]
            for base_line in base_lines
        )

        delta_raw_amount = self._get_delta_amount_to_reach_target(
            target_amount=expected_total_excluded,
            target_currency=suffix_currency,
            raw_current_amount=current_raw_total_excluded,
            raw_current_amount_precision_digits=precision_digits,
        )
        tax_details_list = [base_line['tax_details'] for base_line in base_lines]
        parts = self._distribute_delta(
            delta_raw_amount,
            [tax_details[raw_field] for tax_details in tax_details_list],
            rounding=10 ** -precision_digits,
        )
        for tax_details, part in zip(tax_details_list, parts):
            tax_details[raw_field] += part

    @api.model
    def _get_gross_total_without_tax(self, base_line, company, in_foreign_currency=True, precision_digits=None):
        """ Infer the gross total without tax from the base line.

        :param base_line:                   A base line (see '_prepare_base_line_for_taxes_computation').
        :param company:                     The company owning the base line.
        :param in_foreign_currency:         True if to be applied on amounts expressed in foreign currency,
                                            False for amounts expressed in company currency.
        :param precision_digits:            The precision to be used to round.
        :return:                            The gross total without tax.
        """
        suffix = '_currency' if in_foreign_currency else ''

        tax_details = base_line['tax_details']
        raw_total_excluded = tax_details[f'raw_total_excluded{suffix}']

        discount_factor = 1 - (base_line['discount'] / 100.0)
        if discount_factor:
            raw_gross_total_excluded = raw_total_excluded / discount_factor
        elif in_foreign_currency:
            raw_gross_total_excluded = base_line['price_unit'] * base_line['quantity']
        elif base_line['rate']:
            raw_gross_total_excluded = base_line['price_unit'] * base_line['quantity'] / base_line['rate']
        else:
            raw_gross_total_excluded = 0.0
        if precision_digits is not None:
            raw_gross_total_excluded = float_round(raw_gross_total_excluded, precision_digits=precision_digits)
        return raw_gross_total_excluded

    @api.model
    def _get_price_unit_without_tax(self, base_line, company, raw_gross_total_excluded, in_foreign_currency=True, precision_digits=None):
        """ Infer the gross price unit without tax from the base line.

        :param base_line:                   A base line (see '_prepare_base_line_for_taxes_computation').
        :param company:                     The company owning the base line.
        :param raw_gross_total_excluded:    The gross total without tax.
        :param in_foreign_currency:         True if to be applied on amounts expressed in foreign currency,
                                            False for amounts expressed in company currency.
        :param precision_digits:            The precision to be used to round.
        :return:                            The gross price unit without tax.
        """
        if (
            (precision_digits and float_is_zero(raw_gross_total_excluded, precision_digits=precision_digits))
            or not raw_gross_total_excluded
        ):
            if in_foreign_currency:
                raw_gross_price_unit = base_line['price_unit']
            elif base_line['rate']:
                raw_gross_price_unit = base_line['price_unit'] / base_line['rate']
            else:
                raw_gross_price_unit = 0.0
        elif not base_line['quantity']:
            raw_gross_price_unit = raw_gross_total_excluded
        else:
            raw_gross_price_unit = raw_gross_total_excluded / base_line['quantity']

        if precision_digits is not None:
            raw_gross_price_unit = float_round(raw_gross_price_unit, precision_digits=precision_digits)
        return raw_gross_price_unit

    @api.model
    def _get_discount_amount_without_tax(self, base_line, company, raw_gross_total_excluded, in_foreign_currency=True, precision_digits=None):
        """ Infer the discount amount without tax from the base line.

        :param base_line:                   A base line (see '_prepare_base_line_for_taxes_computation').
        :param company:                     The company owning the base line.
        :param raw_gross_total_excluded:    The gross total without tax.
        :param in_foreign_currency:         True if to be applied on amounts expressed in foreign currency,
                                            False for amounts expressed in company currency.
        :param precision_digits:            The precision to be used to round.
        :return:                            The discount amount without tax.
        """
        suffix = '_currency' if in_foreign_currency else ''
        raw_discount_amount = raw_gross_total_excluded - base_line['tax_details'][f'raw_total_excluded{suffix}']

        if precision_digits is not None:
            raw_discount_amount = float_round(raw_discount_amount, precision_digits=precision_digits)
        return raw_discount_amount

    @api.model
    def _add_and_round_raw_gross_total_excluded_and_discount(
        self,
        base_lines,
        company,
        precision_digits=6,
        apply_strict_tolerance=False,
        in_foreign_currency=True,
    ):
        """ Compute and add 'raw_gross_total_excluded[_currency]' / 'raw_gross_price_unit[_currency]' / 'raw_discount_amount[_currency]'
        to the tax details according 'precision_digits' / 'in_foreign_currency'.

        :param base_lines:                  A list of python dictionaries created using the '_prepare_base_line_for_taxes_computation' method.
        :param company:                     The company owning the base lines.
        :param precision_digits:            The precision to be used to round.
        :param apply_strict_tolerance:      A flag ensuring a strict equality between rounded and raw amounts such as
                                                ROUND(SUM(raw_total_excluded + raw_discount_amount FOREACH base_line), precision_digits)
                                                and SUM(total_excluded FOREACH base_line) + ROUND(SUM(raw_discount_amount FOREACH base_line))
                                            If specified, the difference will be spread into the 'raw_gross_total_excluded' to satisfy the
                                            equality.
        :param in_foreign_currency:         True if to be applied on amounts expressed in foreign currency,
                                            False for amounts expressed in company currency.
        """
        if not base_lines:
            return

        suffix_currency = base_lines[0]['currency_id'] if in_foreign_currency else company.currency_id
        suffix = '_currency' if in_foreign_currency else ''
        raw_field = f'raw_total_excluded{suffix}'

        for base_line in base_lines:
            tax_details = base_line['tax_details']
            raw_total_excluded = tax_details[raw_field]

            global_discount_sum = 0.0
            discount_factor = 1 - (base_line['discount'] / 100.0)
            if discount_factor:
                raw_gross_total_excluded = (raw_total_excluded - global_discount_sum) / discount_factor
            elif suffix == '_currency':
                raw_gross_total_excluded = base_line['price_unit'] * base_line['quantity']
            elif base_line['rate']:
                raw_gross_total_excluded = base_line['price_unit'] * base_line['quantity'] / base_line['rate']
            else:
                raw_gross_total_excluded = 0.0
            tax_details[f'raw_gross_total_excluded{suffix}'] = float_round(raw_gross_total_excluded, precision_digits=precision_digits)

            # Same as before but per unit.
            raw_gross_price_unit = self._get_price_unit_without_tax(
                base_line=base_line,
                company=company,
                raw_gross_total_excluded=raw_gross_total_excluded,
                in_foreign_currency=in_foreign_currency,
                precision_digits=precision_digits,
            )
            tax_details[f'raw_gross_price_unit{suffix}'] = raw_gross_price_unit

            # Compute the amount of the discount due to the 'discount' value set on 'base_line'.
            raw_discount_amount = self._get_discount_amount_without_tax(
                base_line=base_line,
                company=company,
                raw_gross_total_excluded=raw_gross_total_excluded,
                in_foreign_currency=in_foreign_currency,
                precision_digits=precision_digits,
            )
            tax_details[f'raw_discount_amount{suffix}'] = raw_discount_amount

        # Tolerance.
        if not apply_strict_tolerance:
            return

        def grouping_function(base_line, tax_data):
            return True

        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(base_lines, grouping_function)
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        expected_total_excluded = sum(
            values[f'total_excluded{suffix}']
            for values in values_per_grouping_key.values()
        )
        raw_total_discount_amount = sum(
            base_line['tax_details'][f'raw_discount_amount{suffix}']
            for values in values_per_grouping_key.values()
            for base_line, _taxes_data in values['base_line_x_taxes_data']
        )
        raw_total_gross_amount = sum(
            base_line['tax_details'][f'raw_gross_total_excluded{suffix}']
            for values in values_per_grouping_key.values()
            for base_line, _taxes_data in values['base_line_x_taxes_data']
        )
        total_discount_amount = suffix_currency.round(raw_total_discount_amount)
        expected_total_gross_amount = expected_total_excluded + total_discount_amount

        delta_raw_amount = self._get_delta_amount_to_reach_target(
            target_amount=expected_total_gross_amount,
            target_currency=suffix_currency,
            raw_current_amount=raw_total_gross_amount,
            raw_current_amount_precision_digits=precision_digits,
        )
        tax_details_list = [
            base_line['tax_details']
            for values in values_per_grouping_key.values()
            for base_line, _taxes_data in values['base_line_x_taxes_data']
        ]
        parts = self._distribute_delta(
            delta_raw_amount,
            [tax_details[f'raw_total_excluded{suffix}'] for tax_details in tax_details_list],
            rounding=10 ** -precision_digits,
        )
        for tax_details, part in zip(tax_details_list, parts):
            tax_details[f'raw_gross_total_excluded{suffix}'] += part

    @api.model
    def _round_raw_gross_total_excluded_and_discount(
        self,
        base_lines,
        company,
        in_foreign_currency=True,
    ):
        """ Round the 'raw_gross_total_excluded[_currency]' and 'raw_discount_amount[_currency]' computed by
        '_add_and_round_raw_gross_total_excluded_and_discount' into 'gross_total_excluded[_currency]' and 'discount_amount[_currency]'.
        The rounding differences are spread across the base lines so that the gross total minus the discount gives exactly
        the untaxed amount.

        :param base_lines:          A list of base lines generated by '_prepare_base_line_for_taxes_computation' having their tax details.
        :param company:             The company owning the base lines.
        :param in_foreign_currency: True if to be applied on amounts expressed in foreign currency,
                                    False for amounts expressed in company currency.
        """
        if not base_lines:
            return

        suffix_currency = base_lines[0]['currency_id'] if in_foreign_currency else company.currency_id
        suffix = '_currency' if in_foreign_currency else ''

        # Raw rounding.
        current_gross_total_excluded = 0.0
        current_discount_amount = 0.0
        current_raw_discount_amount = 0.0
        for base_line in base_lines:
            tax_details = base_line['tax_details']
            gross_total_excluded = tax_details[f'gross_total_excluded{suffix}'] = float_round(
                value=tax_details[f'raw_gross_total_excluded{suffix}'],
                precision_rounding=suffix_currency.rounding,
            )
            current_gross_total_excluded += gross_total_excluded

            raw_discount_amount = tax_details[f'raw_discount_amount{suffix}']
            discount_amount = tax_details[f'discount_amount{suffix}'] = float_round(
                value=raw_discount_amount,
                precision_rounding=suffix_currency.rounding,
            )
            current_discount_amount += discount_amount
            current_raw_discount_amount += raw_discount_amount

        # Collect the 'total_excluded'.
        def grouping_function(base_line, tax_data):
            return True

        base_lines_aggregated_values = self._aggregate_base_lines_tax_details(base_lines, grouping_function)
        values_per_grouping_key = self._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        expected_total_excluded = sum(
            values[f'total_excluded{suffix}']
            for values in values_per_grouping_key.values()
        )

        # Fix rounding issues for 'gross_total_excluded'.
        # Note: 'expected_gross_total_excluded' contains also the 'delta_total_excluded' to put all the difference due to the
        # global taxes rounding on it instead of putting it on 'discount_amount' since the discount won't always be there.
        expected_gross_total_excluded = expected_total_excluded + float_round(
            value=current_raw_discount_amount,
            precision_rounding=suffix_currency.rounding,
        )

        # By default, we avoid to have more than one cent as a difference per line.
        tax_details_list = [base_line['tax_details'] for base_line in base_lines]
        weights = [1.0] * len(tax_details_list)
        parts = self._distribute_delta(
            expected_gross_total_excluded - current_gross_total_excluded,
            weights,
            rounding=suffix_currency.rounding,
        )
        for tax_details, part in zip(tax_details_list, parts):
            tax_details[f'gross_total_excluded{suffix}'] += part

        # Fix rounding issues for 'discount_amount'.
        expected_discount_amount = expected_gross_total_excluded - expected_total_excluded
        parts = self._distribute_delta(
            expected_discount_amount - current_discount_amount,
            weights,
            rounding=suffix_currency.rounding,
        )
        for tax_details, part in zip(tax_details_list, parts):
            tax_details[f'discount_amount{suffix}'] += part
