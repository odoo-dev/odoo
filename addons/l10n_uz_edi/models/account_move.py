import re
from decimal import ROUND_HALF_UP, Decimal

from odoo import api, fields, models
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
        compute='_compute_l10n_uz_edi_contract_number',
        store=True,
        readonly=False,
        help="Number of the contract the invoice is issued under, required on every Uzbek e-invoice.",
    )
    l10n_uz_edi_contract_date = fields.Date(
        string="Contract Date",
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

    @api.depends('country_code', 'move_type', 'invoice_origin')
    def _compute_l10n_uz_edi_contract_number(self):
        for move in self:
            if move._l10n_uz_edi_is_applicable() and not move.l10n_uz_edi_contract_number:
                move.l10n_uz_edi_contract_number = move.invoice_origin
            else:
                move.l10n_uz_edi_contract_number = move.l10n_uz_edi_contract_number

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
        """ Return the taxes of the line that map to an Uzbek VAT rate and the ones that do not. """
        taxes = line.tax_ids.flatten_taxes_hierarchy()
        vat_taxes = taxes.filtered(lambda t: t._l10n_uz_edi_get_vat_rate())
        return vat_taxes, taxes - vat_taxes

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
            vat_tax._l10n_uz_edi_get_vat_rate() in ('standard', 'zero')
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
            if vat_rate == 'standard':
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
                'has_vat': any(line['vat_rate'] in ('standard', 'zero') for line in lines),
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
        res = super().button_draft()
        self.filtered('l10n_uz_edi_state').l10n_uz_edi_state = False
        return res
