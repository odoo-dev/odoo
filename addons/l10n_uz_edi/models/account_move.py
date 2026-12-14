import re
from decimal import ROUND_HALF_UP, Decimal

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

L10N_UZ_EDI_INVOICE_TYPES = [
    ('standard', "Standard"),
    ('corrective', "Corrective"),
    ('additional', "Additional"),
    ('unilateral', "Unilateral"),
    ('export', "Export"),
    ('import', "Import"),
    ('to_individual', "To Individual"),
]
L10N_UZ_EDI_STATES = [
    ('not_applicable', "Not Applicable"),
    ('to_send', "To Send"),
    ('signing', "Signing"),
    ('sent', "Sent"),
    ('registered', "Registered"),
    ('accepted', "Accepted"),
    ('rejected', "Rejected"),
    ('cancelled', "Cancelled"),
]
L10N_UZ_EDI_VAT_RATES = ('standard', 'reduced', 'zero', 'exempt')
L10N_UZ_EDI_RISK_STATUSES = [
    ('unknown', "Unknown"),
    ('green', "Green"),
    ('red', "Red"),
]


def _l10n_uz_edi_digits(value):
    """ Keep only the digits of an identifier, None when nothing is left. """
    return re.sub(r'\D', '', value or '') or None


def _l10n_uz_edi_text(value):
    """ Trim a name and collapse its inner whitespace, None when nothing is left. """
    return ' '.join((value or '').split()) or None


def _l10n_uz_edi_address(partner):
    return ', '.join(filter(None, (_l10n_uz_edi_text(partner[fname]) for fname in ('street', 'street2', 'city')))) or None


def _l10n_uz_edi_amount(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class AccountMove(models.Model):
    _inherit = 'account.move'

    l10n_uz_edi_invoice_type = fields.Selection(
        selection=L10N_UZ_EDI_INVOICE_TYPES,
        string="E-invoice Type",
        compute='_compute_l10n_uz_edi_invoice_type',
        store=True,
        readonly=False,
        copy=False,
        tracking=True,
        help="Type of the Uzbek e-invoice. Credit notes are corrective and debit notes are additional e-invoices.",
    )
    l10n_uz_edi_original_move_id = fields.Many2one(
        comodel_name='account.move',
        string="Original Invoice",
        compute='_compute_l10n_uz_edi_original_move_id',
        store=True,
        readonly=False,
        copy=False,
        help="Registered e-invoice corrected or completed by this corrective or additional e-invoice.",
    )
    l10n_uz_edi_contract_number = fields.Char(
        string="Contract Number",
        compute='_compute_l10n_uz_edi_contract',
        store=True,
        readonly=False,
        help="Number of the contract the invoice is issued under, required on every Uzbek e-invoice.",
    )
    l10n_uz_edi_contract_date = fields.Date(
        string="Contract Date",
        compute='_compute_l10n_uz_edi_contract',
        store=True,
        readonly=False,
        help="Date of the contract the invoice is issued under, required on every Uzbek e-invoice.",
    )
    l10n_uz_edi_state = fields.Selection(
        selection=L10N_UZ_EDI_STATES,
        string="E-invoice Status",
        copy=False,
        tracking=True,
    )
    l10n_uz_edi_risk_status = fields.Selection(
        selection=L10N_UZ_EDI_RISK_STATUSES,
        string="Risk Status",
        copy=False,
        tracking=True,
        help="Tax risk status of the counterpart. The input VAT of a supplier with a red status cannot be deducted.",
    )
    # Operator adapters add their value with selection_add, as on the company.
    l10n_uz_edi_operator = fields.Selection(
        selection=[],
        string="E-invoicing Operator",
        copy=False,
    )
    l10n_uz_edi_operator_uid = fields.Char(
        string="Operator Document ID",
        copy=False,
    )
    l10n_uz_edi_error = fields.Text(
        string="E-invoice Error",
        copy=False,
    )
    # Copied, so that the reversal of a reclassification entry stays linked to the bill.
    l10n_uz_edi_risk_source_move_id = fields.Many2one(
        comodel_name='account.move',
        string="Reclassified Bill",
        readonly=True,
        index='btree_not_null',
        help="Vendor bill whose input VAT this entry blocks or releases.",
    )
    l10n_uz_edi_risk_reclass_move_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='l10n_uz_edi_risk_source_move_id',
        string="VAT Reclassifications",
        readonly=True,
        copy=False,
    )
    l10n_uz_edi_vat_blocked = fields.Boolean(
        string="Input VAT Blocked",
        compute='_compute_l10n_uz_edi_vat_blocked',
        help="The input VAT of this bill is kept out of the VAT return because the supplier has a red risk status.",
    )

    # -------------------------------------------------------------------------
    # COMPUTE METHODS
    # -------------------------------------------------------------------------

    @api.depends('country_code', 'move_type', 'debit_origin_id')
    def _compute_l10n_uz_edi_invoice_type(self):
        for move in self:
            if not move._l10n_uz_edi_is_applicable():
                move.l10n_uz_edi_invoice_type = False
            elif move.move_type == 'out_refund':
                move.l10n_uz_edi_invoice_type = 'corrective'
            elif move.debit_origin_id:
                move.l10n_uz_edi_invoice_type = 'additional'
            elif move.l10n_uz_edi_invoice_type in (False, 'corrective', 'additional'):
                move.l10n_uz_edi_invoice_type = 'standard'

    @api.depends('country_code', 'move_type', 'reversed_entry_id', 'debit_origin_id')
    def _compute_l10n_uz_edi_original_move_id(self):
        for move in self:
            if move._l10n_uz_edi_is_applicable():
                move.l10n_uz_edi_original_move_id = (
                    move.reversed_entry_id or move.debit_origin_id or move.l10n_uz_edi_original_move_id
                )
            else:
                move.l10n_uz_edi_original_move_id = False

    @api.depends('country_code', 'move_type', 'l10n_uz_edi_original_move_id')
    def _compute_l10n_uz_edi_contract(self):
        """ Credit and debit notes are issued under the contract of the original invoice. """
        for move in self:
            original = move.l10n_uz_edi_original_move_id
            if move._l10n_uz_edi_is_applicable() and original:
                move.l10n_uz_edi_contract_number = move.l10n_uz_edi_contract_number or original.l10n_uz_edi_contract_number
                move.l10n_uz_edi_contract_date = move.l10n_uz_edi_contract_date or original.l10n_uz_edi_contract_date
            else:
                move.l10n_uz_edi_contract_number = move.l10n_uz_edi_contract_number
                move.l10n_uz_edi_contract_date = move.l10n_uz_edi_contract_date

    @api.depends(
        'country_code', 'move_type',
        'line_ids.balance', 'line_ids.tax_tag_ids',
        'l10n_uz_edi_risk_reclass_move_ids.state',
        'l10n_uz_edi_risk_reclass_move_ids.line_ids.balance',
        'l10n_uz_edi_risk_reclass_move_ids.line_ids.tax_tag_ids',
    )
    def _compute_l10n_uz_edi_vat_blocked(self):
        tax_tag = self._l10n_uz_edi_get_vat_block_tags().filtered(lambda tag: tag.name == '17(T)')
        for move in self:
            if not tax_tag or move.country_code != 'UZ' or not move.is_purchase_document():
                move.l10n_uz_edi_vat_blocked = False
                continue
            reclass_moves = move.l10n_uz_edi_risk_reclass_move_ids.filtered(lambda m: m.state == 'posted')
            blocked_vat = sum(
                (move.line_ids + reclass_moves.line_ids).filtered(lambda line: tax_tag in line.tax_tag_ids).mapped('balance')
            )
            move.l10n_uz_edi_vat_blocked = not move.company_currency_id.is_zero(blocked_vat)

    @api.depends('l10n_uz_edi_risk_status', 'l10n_uz_edi_error')
    def _compute_alerts(self):
        # EXTENDS 'account'
        super()._compute_alerts()

    # -------------------------------------------------------------------------
    # CONSTRAINT METHODS
    # -------------------------------------------------------------------------

    @api.constrains('l10n_uz_edi_invoice_type', 'move_type', 'debit_origin_id')
    def _check_l10n_uz_edi_invoice_type(self):
        for move in self.filtered(lambda m: m._l10n_uz_edi_is_applicable() and m.l10n_uz_edi_invoice_type):
            invoice_type = move.l10n_uz_edi_invoice_type
            if move.move_type == 'out_refund':
                if invoice_type != 'corrective':
                    raise ValidationError(self.env._("A credit note can only be a corrective e-invoice."))
            elif move.debit_origin_id:
                if invoice_type != 'additional':
                    raise ValidationError(self.env._("A debit note can only be an additional e-invoice."))
            elif invoice_type in ('corrective', 'additional'):
                raise ValidationError(self.env._(
                    "Corrective and additional e-invoices are created by issuing a credit note or a debit note "
                    "on the original invoice.",
                ))

    # -------------------------------------------------------------------------
    # CRUD METHODS
    # -------------------------------------------------------------------------

    def write(self, vals):
        # EXTENDS 'account'
        res = super().write(vals)
        if 'l10n_uz_edi_risk_status' in vals:
            self.filtered(
                lambda m: m.state == 'posted' and m.country_code == 'UZ' and m.is_purchase_document()
            )._l10n_uz_edi_sync_vat_block()
        return res

    # -------------------------------------------------------------------------
    # BUSINESS METHODS
    # -------------------------------------------------------------------------

    def _l10n_uz_edi_is_applicable(self):
        self.ensure_one()
        return self.country_code == 'UZ' and self.move_type in ('out_invoice', 'out_refund')

    def _l10n_uz_edi_get_seller_bank(self):
        self.ensure_one()
        company_partner = self.company_id.partner_id
        if self.partner_bank_id and self.partner_bank_id.partner_id == company_partner:
            return self.partner_bank_id
        return company_partner.bank_ids[:1]

    def _l10n_uz_edi_get_operator_adapter(self):
        self.ensure_one()
        operator = self.l10n_uz_edi_operator or self.company_id.l10n_uz_edi_operator
        if not operator:
            raise UserError(self.env._("Select the e-invoicing operator of the company in the Accounting settings."))
        return self.env[f'l10n_uz_edi.operator.{operator}']

    def _l10n_uz_edi_get_line_vat_taxes(self, line):
        """ Return the taxes of the line that map to an Uzbek VAT rate and the ones that are not Uzbek taxes.
        Turnover taxes are Uzbek taxes but not VAT: they are in neither. """
        taxes = line.tax_ids.flatten_taxes_hierarchy()
        vat_taxes = taxes.filtered(lambda t: t._l10n_uz_edi_get_vat_rate() in L10N_UZ_EDI_VAT_RATES)
        other_taxes = taxes.filtered(lambda t: not t._l10n_uz_edi_get_vat_rate())
        return vat_taxes, other_taxes

    def _l10n_uz_edi_validate_mandatory_fields(self):
        """ Return the user-facing messages of every mandatory e-invoice data that is missing or wrong. """
        self.ensure_one()
        _ = self.env._
        errors = []
        company = self.company_id
        company_partner = company.partner_id
        product_lines = self.invoice_line_ids.filtered(lambda line: line.display_type == 'product')

        # Seller
        if not company.vat or not company.vat.isdigit() or len(company.vat) != 9:
            errors.append(_("Set the company INN (9 digits) in Settings before sending e-invoices."))
        bank = self._l10n_uz_edi_get_seller_bank()
        if bank and not bank.clearing_number:
            errors.append(_("The company bank account is missing an MFO code."))
        if (
            not bank
            or not bank.sanitized_account_number
            or not bank.sanitized_account_number.isdigit()
            or len(bank.sanitized_account_number) != 20
            or not bank.bank_name
        ):
            errors.append(_("The company bank account must have a 20-digit account number and a bank name."))
        if not company_partner.street or not company_partner.city:
            errors.append(_("Set the company address (street and city)."))
        has_vat_lines = any(
            vat_tax._l10n_uz_edi_get_vat_rate() in ('standard', 'reduced', 'zero')
            for line in product_lines
            for vat_tax in self._l10n_uz_edi_get_line_vat_taxes(line)[0]
        )
        if has_vat_lines and not company_partner._get_additional_identifier('UZ_EN'):
            errors.append(_("Enter your VAT Registration code (12 digits) in the additional identifiers of the company."))

        # Buyer
        buyer = self.commercial_partner_id
        if buyer.country_code in ('UZ', False):
            buyer_id = buyer.vat or ''
            if not buyer_id.isdigit() or len(buyer_id) not in (9, 14):
                errors.append(_(
                    "Set the TIN (9 digits) or PINFL (14 digits) on customer '%s'.", buyer.display_name,
                ))
            elif len(buyer_id) == 9 and (not buyer.street or not buyer.city):
                errors.append(_("Set the address (street and city) of customer '%s'.", buyer.display_name))

        # Lines
        for line_number, line in enumerate(product_lines, start=1):
            if not line.l10n_uz_edi_ikpu_code:
                if line.product_id:
                    errors.append(_(
                        "Product '%s' has no IKPU code. Look it up from the state catalogue.",
                        line.product_id.display_name,
                    ))
                else:
                    errors.append(_("Line '%s' has no IKPU code.", line.name))
            if line.product_uom_id and not line.product_uom_id.l10n_uz_edi_uom_code:
                errors.append(_(
                    "Unit of measure '%s' is not mapped to any state-approved UoM code.", line.product_uom_id.name,
                ))
            vat_taxes, other_taxes = self._l10n_uz_edi_get_line_vat_taxes(line)
            for tax in other_taxes:
                errors.append(_(
                    "Tax '%(tax)s' on line %(line)s is not a recognised Uzbek VAT tax.",
                    tax=tax.name,
                    line=line_number,
                ))
            if len(vat_taxes) > 1:
                errors.append(_("Line %s carries more than one Uzbek VAT tax.", line_number))

        # Header
        if not self.l10n_uz_edi_contract_number or not self.l10n_uz_edi_contract_date:
            errors.append(_("Enter the contract number and date - required on every e-invoice."))
        if self.l10n_uz_edi_invoice_type in ('corrective', 'additional') and (
            not self.l10n_uz_edi_original_move_id or self.l10n_uz_edi_original_move_id.state != 'posted'
        ):
            errors.append(_(
                "Select the original invoice. Corrective and additional e-invoices must reference a registered e-invoice.",
            ))

        # The same product or unit of measure can be on several lines: report it once.
        return list(dict.fromkeys(errors))

    def _l10n_uz_edi_build_canonical_document(self):
        """ Build the operator-neutral e-invoice: the operator adapters serialise it into their own format.
        Every amount is a positive Decimal in the company currency (UZS). """
        self.ensure_one()
        company = self.company_id
        company_partner = company.partner_id
        bank = self._l10n_uz_edi_get_seller_bank()
        buyer = self.commercial_partner_id
        buyer_id = _l10n_uz_edi_digits(buyer.vat) if buyer.country_code in ('UZ', False) else None
        original = self.l10n_uz_edi_original_move_id

        lines = []
        product_lines = self.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        for line_number, line in enumerate(product_lines, start=1):
            quantity = Decimal(str(line.quantity))
            balance = Decimal(str(abs(line.balance)))
            unit_price = _l10n_uz_edi_amount(balance / quantity if quantity else balance)
            total_excl_vat = _l10n_uz_edi_amount(quantity * unit_price)
            vat_tax = self._l10n_uz_edi_get_line_vat_taxes(line)[0][:1]
            vat_rate = vat_tax._l10n_uz_edi_get_vat_rate() if vat_tax else None
            if vat_rate in ('standard', 'reduced'):
                vat_amount = _l10n_uz_edi_amount(total_excl_vat * Decimal(str(vat_tax.amount)) / 100)
            else:
                vat_amount = _l10n_uz_edi_amount(0)
            product_template = line.product_id.product_tmpl_id
            lines.append({
                'line_number': line_number,
                'ikpu_code': _l10n_uz_edi_digits(line.l10n_uz_edi_ikpu_code),
                'ikpu_name': _l10n_uz_edi_text(product_template.l10n_uz_edi_ikpu_name),
                'package_code': _l10n_uz_edi_digits(product_template.l10n_uz_edi_package_code),
                'description': _l10n_uz_edi_text(line.name or line.product_id.display_name),
                'uom_code': _l10n_uz_edi_text(line.product_uom_id.l10n_uz_edi_uom_code),
                'quantity': quantity,
                'unit_price_excl_vat': unit_price,
                'line_total_excl_vat': total_excl_vat,
                'vat_rate': vat_rate,
                'vat_amount': vat_amount,
                'line_total_incl_vat': total_excl_vat + vat_amount,
            })

        total_excl_vat = sum((line['line_total_excl_vat'] for line in lines), _l10n_uz_edi_amount(0))
        total_vat = sum((line['vat_amount'] for line in lines), _l10n_uz_edi_amount(0))
        return {
            'uz_document_type': 'invoice',
            'uz_invoice_type': self.l10n_uz_edi_invoice_type,
            'document_number': self.name,
            'document_date': self.invoice_date,
            'contract': {
                'number': self.l10n_uz_edi_contract_number or None,
                'date': self.l10n_uz_edi_contract_date or None,
            },
            'original_document': {
                'number': original.name,
                'date': original.invoice_date,
                'operator_uid': original.l10n_uz_edi_operator_uid or None,
            } if original else None,
            'currency': 'UZS',
            'seller': {
                'inn': _l10n_uz_edi_digits(company.vat),
                'name': _l10n_uz_edi_text(company.name),
                'address': _l10n_uz_edi_address(company_partner),
                'vat_reg_code': _l10n_uz_edi_digits(company_partner._get_additional_identifier('UZ_EN')),
                'bank': {
                    'account': _l10n_uz_edi_digits(bank.account_number),
                    'mfo': _l10n_uz_edi_digits(bank.clearing_number),
                    'name': _l10n_uz_edi_text(bank.bank_name),
                },
            },
            'buyer': {
                'inn': buyer_id if buyer_id and len(buyer_id) == 9 else None,
                'pinfl': buyer_id if buyer_id and len(buyer_id) == 14 else None,
                'name': _l10n_uz_edi_text(buyer.name),
                'address': _l10n_uz_edi_address(buyer),
            },
            'lines': lines,
            'totals': {
                'total_excl_vat': total_excl_vat,
                'total_vat': total_vat,
                'total_incl_vat': total_excl_vat + total_vat,
            },
            'flags': {
                'has_vat': any(line['vat_rate'] in ('standard', 'reduced', 'zero') for line in lines),
                'has_excise': False,
                'has_marking': False,
            },
        }

    def _get_alerts(self):
        # EXTENDS 'account'
        alerts = super()._get_alerts()
        if self.country_code == 'UZ' and self.is_invoice() and self.l10n_uz_edi_risk_status == 'red':
            if self.is_purchase_document():
                alerts['l10n_uz_edi_risk_red'] = {
                    'level': 'danger',
                    'message': self.env._(
                        "The supplier has a red risk status: the input VAT of this bill cannot be deducted.",
                    ),
                }
            else:
                alerts['l10n_uz_edi_risk_red'] = {
                    'level': 'warning',
                    'message': self.env._(
                        "The customer has a red risk status: the customer may not be able to deduct the input VAT of this invoice.",
                    ),
                }
        if self.l10n_uz_edi_error:
            alerts['l10n_uz_edi_error'] = {
                'level': 'danger',
                'message': self.l10n_uz_edi_error,
            }
        return alerts

    def _post(self, soft=True):
        # EXTENDS 'account'
        errors = []
        uz_moves = self.filtered(lambda m: m._l10n_uz_edi_is_applicable())
        for move in uz_moves:
            if move_errors := move._l10n_uz_edi_validate_mandatory_fields():
                if len(uz_moves) > 1:
                    move_errors.insert(0, move.display_name)
                errors.append('\n'.join(move_errors))
        if errors:
            raise UserError('\n\n'.join(errors))
        self._l10n_uz_edi_swap_high_risk_taxes()

        posted = super()._post(soft=soft)

        posted.filtered(lambda m: m._l10n_uz_edi_is_applicable()).l10n_uz_edi_state = 'to_send'
        posted.filtered(
            lambda m: m.country_code == 'UZ' and m.is_invoice() and not m.l10n_uz_edi_risk_status
        ).l10n_uz_edi_risk_status = 'unknown'
        return posted

    def button_draft(self):
        # EXTENDS 'account'
        if any(
            move.l10n_uz_edi_operator_uid or move.l10n_uz_edi_state in ('registered', 'accepted')
            for move in self
        ):
            raise UserError(self.env._(
                "An e-invoice already sent to the operator cannot be reset to draft. "
                "Issue a corrective e-invoice (credit note) instead.",
            ))
        if any(move.l10n_uz_edi_risk_reclass_move_ids.filtered(lambda m: m.state == 'posted') for move in self):
            raise UserError(self.env._(
                "A bill with a posted input VAT reclassification cannot be reset to draft. "
                "Issue a credit note instead.",
            ))
        res = super().button_draft()
        self.filtered('l10n_uz_edi_state').l10n_uz_edi_state = False
        return res

    def _l10n_uz_edi_swap_high_risk_taxes(self):
        """ Put the high-risk purchase tax on the draft bills of red suppliers, and the standard one back on the
        bills of green suppliers, so that the input VAT of a red supplier is blocked from the VAT return. """
        for move in self.filtered(
            lambda m: m.state == 'draft' and m.country_code == 'UZ' and m.is_purchase_document()
        ):
            if move.l10n_uz_edi_risk_status not in ('red', 'green'):
                continue
            ChartTemplate = self.env['account.chart.template'].with_company(move.company_id)
            standard_tax = ChartTemplate.ref('l10n_uz_tax_purchase_12', raise_if_not_found=False)
            high_risk_tax = ChartTemplate.ref('l10n_uz_tax_purchase_12_high_risk', raise_if_not_found=False)
            if not standard_tax or not high_risk_tax:
                continue
            if move.l10n_uz_edi_risk_status == 'red':
                from_tax, to_tax = standard_tax, high_risk_tax
            else:
                from_tax, to_tax = high_risk_tax, standard_tax
            lines = move.invoice_line_ids.filtered(lambda line: from_tax in line.tax_ids)
            if lines:
                move.write({'invoice_line_ids': [
                    Command.update(line.id, {'tax_ids': [Command.set((line.tax_ids - from_tax + to_tax).ids)]})
                    for line in lines
                ]})

    def _l10n_uz_edi_sync_vat_block(self):
        """ Block or release the input VAT of posted bills whose supplier risk status changed, through a
        reclassification entry dated today: the bill itself, possibly already declared, is never modified. """
        reclass_moves = self.env['account.move']
        for move in self.filtered(
            lambda m: m.state == 'posted' and m.country_code == 'UZ' and m.is_purchase_document()
        ):
            if move.l10n_uz_edi_risk_status == 'red' and not move.l10n_uz_edi_vat_blocked:
                reclass_moves |= move._l10n_uz_edi_create_vat_reclass_move(release=False)
            elif move.l10n_uz_edi_risk_status == 'green' and move.l10n_uz_edi_vat_blocked:
                reclass_moves |= move._l10n_uz_edi_create_vat_reclass_move(release=True)
        return reclass_moves

    def _l10n_uz_edi_get_vat_block_tags(self):
        AccountTag = self.env['account.account.tag']
        country_id = self.env.ref('base.uz').id
        return AccountTag._get_tax_tags('17(B)', country_id) | AccountTag._get_tax_tags('17(T)', country_id)

    def _l10n_uz_edi_create_vat_reclass_move(self, release):
        """ Move the 12% purchase VAT of the bill, and its base, between the blocked tags (12 + 17) and the
        deductible ones (12 only), on the same accounts: only the VAT return changes, not the ledger. """
        self.ensure_one()
        block_tags = self._l10n_uz_edi_get_vat_block_tags()
        base_tag = block_tags.filtered(lambda tag: tag.name == '17(B)')[:1]
        tax_tag = block_tags.filtered(lambda tag: tag.name == '17(T)')[:1]
        ChartTemplate = self.env['account.chart.template'].with_company(self.company_id)
        taxes = self.env['account.tax']
        for xmlid in ('l10n_uz_tax_purchase_12', 'l10n_uz_tax_purchase_12_high_risk'):
            taxes |= ChartTemplate.ref(xmlid, raise_if_not_found=False) or self.env['account.tax']
        source_lines = self.line_ids.filtered(
            lambda line: (line.tax_line_id in taxes or line.tax_ids & taxes)
            and not line.company_currency_id.is_zero(line.balance)
        ) if taxes else self.env['account.move.line']
        if not source_lines or not base_tag or not tax_tag:
            return self.env['account.move']

        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'general'),
        ], limit=1)
        if not journal:
            raise UserError(self.env._(
                "Create a miscellaneous journal in company %s to record the input VAT reclassification.",
                self.company_id.display_name,
            ))

        line_vals_list = []
        for line in source_lines:
            deductible_tags = line.tax_tag_ids - base_tag - tax_tag
            blocked_tags = deductible_tags + (tax_tag if line.tax_line_id else base_tag)
            from_tags, to_tags = (blocked_tags, deductible_tags) if release else (deductible_tags, blocked_tags)
            for balance, tags in ((-line.balance, from_tags), (line.balance, to_tags)):
                line_vals_list.append({
                    'name': line.name,
                    'account_id': line.account_id.id,
                    'partner_id': self.commercial_partner_id.id,
                    'currency_id': self.company_currency_id.id,
                    'amount_currency': balance,
                    'balance': balance,
                    'tax_tag_ids': [Command.set(tags.ids)],
                })
        if release:
            ref = self.env._("Input VAT released: %s", self.name)
        else:
            ref = self.env._("Input VAT blocked: %s", self.name)
        reclass_move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'ref': ref,
            'l10n_uz_edi_risk_source_move_id': self.id,
            'line_ids': [Command.create(line_vals) for line_vals in line_vals_list],
        })
        reclass_move.action_post()
        return reclass_move
