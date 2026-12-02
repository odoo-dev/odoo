# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import defaultdict
from contextlib import contextmanager

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

L10N_IN_ITC_HEAD_TAG_XMLIDS = (
    'l10n_in.tax_tag_igst',
    'l10n_in.tax_tag_cgst',
    'l10n_in.tax_tag_sgst',
    'l10n_in.tax_tag_cess',
    'l10n_in.tax_tag_state_cess',
)
L10N_IN_ITC_REASON_TAG_XMLIDS = {
    'blocked': 'l10n_in.tax_tag_non_itc',
    'others': 'l10n_in.tax_tag_other_non_itc',
}


class AccountMove(models.Model):
    _inherit = 'account.move'

    l10n_in_itc_origin_move_id = fields.Many2one(
        comodel_name='account.move',
        string="ITC Reversal of",
        readonly=True,
        copy=False,
        index='btree_not_null',
        check_company=True,
        help="Vendor bill whose input tax credit is reversed by this entry.",
    )
    l10n_in_itc_reversal_move_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='l10n_in_itc_origin_move_id',
        string="ITC Reversals",
    )
    l10n_in_itc_reversal_count = fields.Integer(compute='_compute_l10n_in_itc_reversal_count')
    # The two fields below are not stored: the percentages live on the bill lines and the
    # section is carried by the GSTR-3B tags of the generated journal items.
    l10n_in_itc_invoice_line_ids = fields.Many2many(
        comodel_name='account.move.line',
        string="Bill Lines",
        compute='_compute_l10n_in_itc_invoice_line_ids',
        inverse='_inverse_l10n_in_itc_invoice_line_ids',
    )
    l10n_in_itc_reversal_reason = fields.Selection(
        selection=[
            ('blocked', "4(B)(1) - Rules 38, 42, 43 & Section 17(5)"),
            ('others', "4(B)(2) - Others"),
        ],
        string="Reversal Section",
        compute='_compute_l10n_in_itc_reversal_reason',
        inverse='_inverse_l10n_in_itc_reversal_reason',
        help="Row of GSTR-3B Table 4(B) in which the reversed credit is reported.",
    )

    @api.depends('l10n_in_itc_reversal_move_ids')
    def _compute_l10n_in_itc_reversal_count(self):
        for move in self:
            move.l10n_in_itc_reversal_count = len(move.l10n_in_itc_reversal_move_ids)

    @api.depends('l10n_in_itc_origin_move_id.invoice_line_ids')
    def _compute_l10n_in_itc_invoice_line_ids(self):
        for move in self:
            move.l10n_in_itc_invoice_line_ids = move.l10n_in_itc_origin_move_id._l10n_in_itc_get_product_lines()

    def _inverse_l10n_in_itc_invoice_line_ids(self):
        # The edited percentages are written on the bill lines by the 'update' commands themselves.
        pass

    @api.depends('line_ids.tax_tag_ids')
    def _compute_l10n_in_itc_reversal_reason(self):
        other_tag = self.env.ref(L10N_IN_ITC_REASON_TAG_XMLIDS['others'], raise_if_not_found=False)
        for move in self:
            if not move.l10n_in_itc_origin_move_id:
                move.l10n_in_itc_reversal_reason = False
            elif other_tag and other_tag in move.line_ids.tax_tag_ids:
                move.l10n_in_itc_reversal_reason = 'others'
            else:
                move.l10n_in_itc_reversal_reason = 'blocked'

    def _inverse_l10n_in_itc_reversal_reason(self):
        reason_tags = self._l10n_in_itc_reason_tags()
        for move in self.filtered('l10n_in_itc_origin_move_id'):
            new_tag = self.env.ref(L10N_IN_ITC_REASON_TAG_XMLIDS[move.l10n_in_itc_reversal_reason or 'blocked'])
            for line in move.line_ids.filtered(lambda line: line.tax_tag_ids & reason_tags):
                line.tax_tag_ids = (line.tax_tag_ids - reason_tags) | new_tag

    # -------------------------------------------------------------------------
    # HELPERS
    # -------------------------------------------------------------------------

    def _l10n_in_itc_get_product_lines(self):
        return self.invoice_line_ids.filtered(lambda line: line.display_type == 'product' and line.tax_ids)

    def _l10n_in_itc_reason_tags(self):
        tags = self.env['account.account.tag']
        for xmlid in L10N_IN_ITC_REASON_TAG_XMLIDS.values():
            tags |= self.env.ref(xmlid, raise_if_not_found=False) or tags
        return tags

    def _l10n_in_itc_head_tags(self):
        tags = self.env['account.account.tag']
        for xmlid in L10N_IN_ITC_HEAD_TAG_XMLIDS:
            tags |= self.env.ref(xmlid, raise_if_not_found=False) or tags
        return tags

    def _l10n_in_itc_get_tax_lines(self):
        """ Tax journal items of the bill carrying input tax credit. On reverse charge taxes,
        the negative repartition is the liability and is left untouched.
        """
        return self.line_ids.filtered(
            lambda line: line.tax_repartition_line_id.factor_percent > 0.0
            and line.tax_repartition_line_id.use_in_tax_closing
        )

    # -------------------------------------------------------------------------
    # ACTIONS
    # -------------------------------------------------------------------------

    def action_l10n_in_reverse_itc(self):
        self.ensure_one()
        if self.country_code != 'IN' or self.state != 'posted' or not self.is_purchase_document(include_receipts=True):
            raise UserError(_("Input tax credit can only be reversed on posted Indian vendor bills."))
        if self.l10n_in_itc_reversal_move_ids.filtered(lambda move: move.state != 'cancel'):
            raise UserError(_("The input tax credit of this bill has already been reversed."))
        product_lines = self._l10n_in_itc_get_product_lines()
        if not product_lines:
            raise UserError(_("This bill has no taxed line, there is no input tax credit to reverse."))
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'general'),
        ], limit=1)
        if not journal:
            raise UserError(_("Please create a miscellaneous journal to record the ITC reversal."))

        # By default, the whole credit is reversed.
        product_lines.l10n_in_itc_deductible_percentage = 0.0
        reversal = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'ref': _("ITC reversal of %s", self.name),
            'l10n_in_itc_origin_move_id': self.id,
        })
        return reversal._get_records_action(name=_("ITC Reversal"))

    def action_l10n_in_view_itc_reversals(self):
        self.ensure_one()
        return self.l10n_in_itc_reversal_move_ids._get_records_action(name=_("ITC Reversals"))

    # -------------------------------------------------------------------------
    # SYNC
    # -------------------------------------------------------------------------

    def _get_sync_stack(self, container):
        stack, update_containers = super()._get_sync_stack(container)
        _tax_container, _invoice_container, misc_container = update_containers()
        stack.append((65, self._sync_l10n_in_itc_reversal(misc_container)))
        return stack, update_containers

    def _l10n_in_itc_reversal_snapshot(self):
        self.ensure_one()
        return frozenset(
            (line.id, line.l10n_in_itc_deductible_percentage)
            for line in self.l10n_in_itc_origin_move_id._l10n_in_itc_get_product_lines()
        )

    @contextmanager
    def _sync_l10n_in_itc_reversal(self, container):
        def is_draft_reversal(move):
            return move.state == 'draft' and move.l10n_in_itc_origin_move_id

        before = {
            move: move._l10n_in_itc_reversal_snapshot()
            for move in container['records']
            if is_draft_reversal(move)
        }
        yield
        for move in container['records']:
            if not is_draft_reversal(move):
                continue
            if move in before and before[move] == move._l10n_in_itc_reversal_snapshot():
                continue
            move._l10n_in_itc_reversal_update_lines()

    def _l10n_in_itc_reversal_get_amounts(self):
        """ Compute the input tax credit to reverse according to the deductible percentage of
        each bill line.

        The per-line tax amounts come from the taxes computation engine, rounded against the
        actual tax journal items of the bill, so a 0% deductibility reverses exactly the amounts
        posted on the bill.

        :return: A tuple (amounts by input tax account, amounts by GSTR-3B head tags),
                 in company currency.
        """
        self.ensure_one()
        bill = self.l10n_in_itc_origin_move_id
        product_lines = bill._l10n_in_itc_get_product_lines()

        total_by_tax = defaultdict(float)
        reversed_by_tax = defaultdict(float)
        base_lines, _tax_lines = bill._get_rounded_base_and_tax_lines()
        for base_line in base_lines:
            record = base_line['record']
            if record not in product_lines:
                continue
            reversed_share = 1.0 - record.l10n_in_itc_deductible_percentage
            for tax_data in base_line['tax_details']['taxes_data']:
                if tax_data.get('is_reverse_charge'):
                    continue
                total_by_tax[tax_data['tax']] += tax_data['tax_amount']
                reversed_by_tax[tax_data['tax']] += tax_data['tax_amount'] * reversed_share

        currency = self.company_currency_id
        head_tags = self._l10n_in_itc_head_tags()
        amount_by_account = defaultdict(float)
        amount_by_head_tags = defaultdict(float)
        for tax_line in bill._l10n_in_itc_get_tax_lines():
            total = total_by_tax[tax_line.tax_line_id]
            if currency.is_zero(total):
                continue
            amount = tax_line.balance * reversed_by_tax[tax_line.tax_line_id] / total
            amount_by_account[tax_line.account_id] += amount
            amount_by_head_tags[tax_line.tax_tag_ids & head_tags] += amount

        def rounded(amounts):
            return {key: currency.round(amount) for key, amount in amounts.items() if not currency.is_zero(amount)}

        return rounded(amount_by_account), rounded(amount_by_head_tags)

    def _l10n_in_itc_reversal_update_lines(self):
        """ (Re)generate the journal items of the reversal entry:
        - per input tax account of the bill, a credit reversing the credit;
        - per GSTR-3B tax head, a debit counterpart carrying the 4(B) tags (the report sums
          debits, so the tags must sit on that side).
        Existing lines are updated in place, so that a counterpart account changed by the user
        is kept. Lines added manually by the user are left untouched.
        """
        self.ensure_one()
        bill = self.l10n_in_itc_origin_move_id
        reason_tags = self._l10n_in_itc_reason_tags()
        head_tags = self._l10n_in_itc_head_tags()
        reason_tag = self.env.ref(L10N_IN_ITC_REASON_TAG_XMLIDS[self.l10n_in_itc_reversal_reason or 'blocked'])
        itc_accounts = bill._l10n_in_itc_get_tax_lines().account_id

        existing_tax_lines = {}
        existing_counterparts = {}
        for line in self.line_ids:
            if line.tax_tag_ids & reason_tags:
                existing_counterparts[line.tax_tag_ids & head_tags] = line
            elif not line.tax_tag_ids and line.account_id in itc_accounts:
                existing_tax_lines[line.account_id] = line

        default_counterpart_account = (
            next(iter(existing_counterparts.values()), self.env['account.move.line']).account_id
            or max(bill._l10n_in_itc_get_product_lines(), key=lambda line: abs(line.balance)).account_id
        )

        amount_by_account, amount_by_head_tags = self._l10n_in_itc_reversal_get_amounts()
        to_write = []
        to_create = []
        for account, amount in amount_by_account.items():
            vals = {'name': _("ITC reversal - %s", account.display_name), 'balance': -amount}
            if line := existing_tax_lines.pop(account, None):
                to_write.append((line, vals))
            else:
                to_create.append({**vals, 'account_id': account.id})
        for tags, amount in amount_by_head_tags.items():
            vals = {
                'name': _("Non-deductible ITC - %s", ', '.join(tags.mapped('name'))),
                'balance': amount,
                'tax_tag_ids': [Command.set((reason_tag | tags).ids)],
            }
            if line := existing_counterparts.pop(tags, None):
                to_write.append((line, vals))
            else:
                to_create.append({**vals, 'account_id': default_counterpart_account.id})

        to_delete = self.env['account.move.line'].union([*existing_tax_lines.values(), *existing_counterparts.values()])
        if to_delete:
            to_delete.with_context(dynamic_unlink=True).unlink()
        for line, vals in to_write:
            line.write(vals)
        if to_create:
            self.env['account.move.line'].create([
                {**vals, 'move_id': self.id, 'currency_id': self.company_currency_id.id}
                for vals in to_create
            ])


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    l10n_in_itc_deductible_percentage = fields.Float(
        string="ITC Deductible",
        default=1.0,
        copy=False,
        help="Share of the input tax credit of this bill line that remains deductible. "
             "Set when reversing the input tax credit of the bill.",
    )

    @api.constrains('l10n_in_itc_deductible_percentage')
    def _check_l10n_in_itc_deductible_percentage(self):
        for line in self:
            if not 0.0 <= line.l10n_in_itc_deductible_percentage <= 1.0:
                raise ValidationError(_("The ITC deductible percentage must be between 0% and 100%."))
