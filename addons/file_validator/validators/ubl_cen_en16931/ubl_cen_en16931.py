# Part of Odoo. See LICENSE file for full copyright and licensing details.
import math
from decimal import Decimal

from ..abstract_tree_validator import WARNING, AbstractTreeValidator, context
from ..evaluator import Evaluator
from ..ubl_common import UBL_NAMESPACES as NS
from .code_lists import (
    ALLOWANCE_REASON_CODES,
    CHARGE_REASON_CODES,
    COUNTRY_CODES,
    CREDIT_NOTE_TYPE_CODES,
    CURRENCY_CODES,
    ELECTRONIC_ADDRESS_SCHEMES,
    ICD_SCHEMES,
    INVOICE_PERIOD_DESCRIPTION_CODES,
    INVOICE_TYPE_CODES,
    ITEM_CLASSIFICATION_SCHEMES,
    MIME_CODES,
    OBJECT_IDENTIFIER_SCHEMES,
    PAYMENT_MEANS_CODES,
    TEXT_SUBJECT_CODES,
    UNIT_CODES,
    VAT_CATEGORY_CODES,
    VAT_COUNTRY_PREFIXES,
    VAT_EXEMPTION_REASON_CODES,
)

# Patterns of CEN-EN16931-UBL.sch.
UBL_MODEL = 'UBL-model'
UBL_SYNTAX = 'UBL-syntax'
CODES_MODEL = 'Codesmodel'


# The code lists as written in the Schematron, which looks the codes up with contains(): with a space, a code can
# match the end of a code of the list followed by the start of the next one.
TEXT_SUBJECT_CODES_STRING = f" {' '.join(sorted(TEXT_SUBJECT_CODES))} "
VAT_COUNTRY_PREFIXES_STRING = f" {' '.join(sorted(VAT_COUNTRY_PREFIXES))} "


def _is_not_negative(amounts):
    """ <amounts> >= 0

    The general comparison of an untyped value with a number casts the value to xs:double. float() accepts more than
    the lexical space of xs:double (e.g. 'inf' or '1_0'), which does not matter: Saxon raises a dynamic error.
    """
    return any(float(Evaluator.string_value(amount)) >= 0 for amount in amounts)


def _compare_with_zero(value):
    """ Compare an untyped value with 0 as Saxon does for ``value > 0`` or ``value >= 0``: -1, 0 or 1.

    The value is cast to xs:double, then Saxon orders the doubles like Java's ``Double.compare``: NaN is greater than
    0 and the negative zero lower than 0 (``'NaN' > 0`` and ``not('-0.0' >= 0)``).
    """
    number = Evaluator.to_double(value)
    if math.isnan(number) or number > 0:
        return 1
    if number < 0 or math.copysign(1, number) < 0:
        return -1
    return 0


def _taxable_amount_bounds(taxable_amount):
    """ ``(xs:decimal(cbc:TaxableAmount - 1), xs:decimal(cbc:TaxableAmount + 1))``

    The arithmetic on the untyped value is done on xs:double, and Saxon converts the double to its exact decimal value.
    """
    number = Evaluator.to_double(taxable_amount)
    lower, upper = number - 1, number + 1
    if not (math.isfinite(lower) and math.isfinite(upper)):
        raise ValueError(f"{number!r} cannot be converted to xs:decimal")
    return Decimal(lower), Decimal(upper)


_ADDITIONAL_DOCUMENT_REFERENCE = f"{{{NS['cac']}}}AdditionalDocumentReference"
_PAYMENT_ID = f"{{{NS['cbc']}}}PaymentID"
_PAYMENT_MEANS_CODE = f"{{{NS['cbc']}}}PaymentMeansCode"

# Cache of the last step of the paths of ``_exists``: (is an attribute, attribute name or Clark tag).
_LAST_STEPS = {}


class UBLCenEn16931(AbstractTreeValidator):
    """ EN 16931 rules bound to UBL 2.1: port of CEN-EN16931-UBL.sch (Schematron version 1.3.16, 2026-04-10).

    One method per assertion of the Schematron (CEN-EN16931-UBL.sch, next to this module), in the same order: the
    order matters for the first-match semantics within a pattern (see ``@context``).

    The rule contexts are the ones of the Schematron, evaluated by lxml in XPath 1.0. Three of their XPath 2.0
    predicates are translated:

    - ``[cbc:ChargeIndicator = false()]`` (resp. ``true()``) becomes
      ``[cbc:ChargeIndicator[normalize-space(.) = 'false' or normalize-space(.) = '0']]`` (resp. 'true' and '1'): in
      XPath 1.0, comparing a node-set with a boolean converts the node-set to a boolean, only checking that it exists;
    - ``[cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT']`` becomes
      ``[cac:TaxScheme[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]``;
    - ``ends-with(name(), 'Amount')`` becomes ``substring(name(), string-length(name()) - 5) = 'Amount'``, the same
      with the other suffixes.
    """

    namespaces = NS

    def _is_vat_scheme(self, ev, tax_category):
        """ [cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT'] """
        return any(
            ev.normalize_space(ev.only(ev.nodes('cbc:ID', tax_scheme))).upper() == 'VAT'
            for tax_scheme in ev.nodes('cac:TaxScheme', tax_category)
        )

    def _has_category(self, ev, node, category_path, category_code, rate=None):
        """ [<category_path>/normalize-space(cbc:ID) = <category_code>][<category_path>/xs:decimal(cbc:Percent) = <rate>]
        (without the second predicate when ``rate`` is None)
        """
        categories = ev.nodes(category_path, node)
        return (
            any(ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) == category_code for category in categories)
            and (
                rate is None
                or any(ev.to_decimal(percent) == rate for category in categories for percent in ev.nodes('cbc:Percent', category))
            )
        )

    def _is_charge(self, ev, allowance_charge, charge_indicator):
        """ [cbc:ChargeIndicator = true()] or [cbc:ChargeIndicator = false()] """
        return any(ev.to_boolean(node) is charge_indicator for node in ev.nodes('cbc:ChargeIndicator', allowance_charge))

    # -----------------------------------------------------------------------------------------------------------------
    # Pattern UBL-model, except the rules specific to a VAT category (they follow).
    # -----------------------------------------------------------------------------------------------------------------

    def _has_at_most_two_decimals(self, ev, node, path):
        """ string-length(substring-after(<path>, '.')) <= 2 """
        return len(ev.string_value(ev.only(ev.nodes(path, node))).partition('.')[2]) <= 2

    def _has_reason(self, ev, allowance_charge):
        """ exists(cbc:AllowanceChargeReason) or exists(cbc:AllowanceChargeReasonCode) """
        return (
            bool(ev.nodes('cbc:AllowanceChargeReason', allowance_charge))
            or bool(ev.nodes('cbc:AllowanceChargeReasonCode', allowance_charge))
        )

    def _vat_categories(self, ev, node, path):
        """ <path>[cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT'] """
        return [category for category in ev.nodes(path, node) if self._is_vat_scheme(ev, category)]

    def _exists_in_vat_scheme(self, ev, node, path, child_path):
        """ exists(<path>[cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT']/<child_path>) """
        return any(
            bool(ev.nodes(child_path, category)) and self._is_vat_scheme(ev, category)
            for category in ev.nodes(path, node)
        )

    def _check_allowance_charge_total(self, ev, monetary_total, total_path, charge_indicator):
        """ Common implementation of BR-CO-11 and BR-CO-12:
        xs:decimal(<total_path>) = (round(sum(
            ../cac:AllowanceCharge[cbc:ChargeIndicator=<charge_indicator>]/xs:decimal(cbc:Amount)
        ) * 10 * 10) div 100)
        or (not(<total_path>) and not(../cac:AllowanceCharge[cbc:ChargeIndicator=<charge_indicator>]))
        """
        allowance_charges = (
            allowance_charge
            for allowance_charge in ev.nodes('../cac:AllowanceCharge', monetary_total)
            if self._is_charge(ev, allowance_charge, charge_indicator)
        )
        total = ev.only(ev.nodes(total_path, monetary_total))
        if total is None:
            return next(allowance_charges, None) is None
        amounts_total = ev.decimal_sum(
            amount
            for allowance_charge in allowance_charges
            for amount in ev.nodes('cbc:Amount', allowance_charge)
        )
        return ev.to_decimal(total) == ev.xpath_round(amounts_total, 2)

    def _is_valid_period(self, ev, period):
        """ (exists(cbc:EndDate) and exists(cbc:StartDate) and xs:date(cbc:EndDate) >= xs:date(cbc:StartDate))
        or not(exists(cbc:StartDate)) or not(exists(cbc:EndDate))
        """
        start_date = ev.only(ev.nodes('cbc:StartDate', period))
        end_date = ev.only(ev.nodes('cbc:EndDate', period))
        return start_date is None or end_date is None or ev.date(end_date) >= ev.date(start_date)

    def _has_tax_amount_at_most_two_decimals(self, ev, root, currency_path):
        """ Common implementation of BR-DEC-13 and BR-DEC-15:
        (//cac:TaxTotal/cbc:TaxAmount[@currencyID = <currency_path>]
            and (string-length(substring-after(//cac:TaxTotal/cbc:TaxAmount[@currencyID = <currency_path>],'.'))<=2))
        or (not(//cac:TaxTotal/cbc:TaxAmount[@currencyID = <currency_path>]))

        In the predicate, <currency_path> is relative to cbc:TaxAmount, not to the root: unless cbc:TaxAmount has such
        a child element, nothing is selected and the rule is satisfied.
        """
        tax_amounts = ev.xpath(root, f'//cac:TaxTotal/cbc:TaxAmount[@currencyID = {currency_path}]')
        return not tax_amounts or len(ev.string_value(tax_amounts[0]).partition('.')[2]) <= 2

    def _has_vat_category_code(self, ev, root, code):
        """ cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID = <code>
        or cac:AllowanceCharge/cac:TaxCategory/cbc:ID = <code>
        or //cac:ClassifiedTaxCategory/cbc:ID = <code>
        """
        return ev.xpath(
            root,
            'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID = $code '
            'or cac:AllowanceCharge/cac:TaxCategory/cbc:ID = $code '
            'or //cac:ClassifiedTaxCategory/cbc:ID = $code',
            code=code,
        )

    @context(
        'cac:AdditionalDocumentReference',
        pattern=UBL_MODEL,
        message="[BR-52]-Each Additional supporting document (BG-24) shall contain a Supporting document reference "
                "(BT-122).",
    )
    def BR_52(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:ID'))))

    @context(
        'cac:AccountingCustomerParty/cac:Party/cbc:EndpointID',
        pattern=UBL_MODEL,
        message="[BR-63]-The Buyer electronic address (BT-49) shall have a Scheme identifier.",
    )
    def BR_63(self, ev):
        return bool(ev.nodes('@schemeID'))

    @context(
        'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress',
        pattern=UBL_MODEL,
        message="[BR-11]-The Buyer postal address shall contain a Buyer country code (BT-55).",
    )
    def BR_11(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:Country/cbc:IdentificationCode'))))

    @context(
        'cac:PaymentMeans/cac:CardAccount/cbc:PrimaryAccountNumberID',
        pattern=UBL_MODEL, flag=WARNING,
        message="[BR-51]-In accordance with card payments security standards an invoice should never include a full "
                "card primary account number (BT-87). At the moment PCI Security Standards Council has defined that "
                "the first 6 digits and last 4 digits are the maximum number of digits to be shown.",
    )
    def BR_51(self, ev):
        return len(ev.normalize_space(ev.node)) <= 10

    @context(
        'cac:Delivery/cac:DeliveryLocation/cac:Address',
        pattern=UBL_MODEL,
        message="[BR-57]-Each Deliver to address (BG-15) shall contain a Deliver to country code (BT-80).",
    )
    def BR_57(self, ev):
        return bool(ev.nodes('cac:Country/cbc:IdentificationCode'))

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-31]-Each Document level allowance (BG-20) shall have a Document level allowance amount (BT-92).",
    )
    def BR_31(self, ev):
        return bool(ev.nodes('cbc:Amount'))

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-32]-Each Document level allowance (BG-20) shall have a Document level allowance VAT category "
                "code (BT-95).",
    )
    def BR_32(self, ev):
        return self._exists_in_vat_scheme(ev, ev.node, 'cac:TaxCategory', 'cbc:ID')

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-33]-Each Document level allowance (BG-20) shall have a Document level allowance reason (BT-97) "
                "or a Document level allowance reason code (BT-98).",
    )
    def BR_33(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-CO-05]-Document level allowance reason code (BT-98) and Document level allowance reason (BT-97) "
                "shall indicate the same type of allowance.",
    )
    def BR_CO_05(self, ev):
        return True

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-CO-21]-Each Document level allowance (BG-20) shall contain a Document level allowance reason "
                "(BT-97) or a Document level allowance reason code (BT-98), or both.",
    )
    def BR_CO_21(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-01]-The allowed maximum number of decimals for the Document level allowance amount (BT-92) "
                "is 2.",
    )
    def BR_DEC_01(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:Amount')

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-02]-The allowed maximum number of decimals for the Document level allowance base amount "
                "(BT-93) is 2.",
    )
    def BR_DEC_02(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:BaseAmount')

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-36]-Each Document level charge (BG-21) shall have a Document level charge amount (BT-99).",
    )
    def BR_36(self, ev):
        return bool(ev.nodes('cbc:Amount'))

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-37]-Each Document level charge (BG-21) shall have a Document level charge VAT category code "
                "(BT-102).",
    )
    def BR_37(self, ev):
        return self._exists_in_vat_scheme(ev, ev.node, 'cac:TaxCategory', 'cbc:ID')

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-38]-Each Document level charge (BG-21) shall have a Document level charge reason (BT-104) or a "
                "Document level charge reason code (BT-105).",
    )
    def BR_38(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-CO-06]-Document level charge reason code (BT-105) and Document level charge reason (BT-104) "
                "shall indicate the same type of charge.",
    )
    def BR_CO_06(self, ev):
        return True

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-CO-22]-Each Document level charge (BG-21) shall contain a Document level charge reason (BT-104) "
                "or a Document level charge reason code (BT-105), or both.",
    )
    def BR_CO_22(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-05]-The allowed maximum number of decimals for the Document level charge amount (BT-99) is 2.",
    )
    def BR_DEC_05(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:Amount')

    @context(
        "/ubl:Invoice/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | /cn:CreditNote/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-06]-The allowed maximum number of decimals for the Document level charge base amount "
                "(BT-100) is 2.",
    )
    def BR_DEC_06(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:BaseAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-12]-An Invoice shall have the Sum of Invoice line net amount (BT-106).",
    )
    def BR_12(self, ev):
        return bool(ev.nodes('cbc:LineExtensionAmount'))

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-13]-An Invoice shall have the Invoice total amount without VAT (BT-109).",
    )
    def BR_13(self, ev):
        return bool(ev.nodes('cbc:TaxExclusiveAmount'))

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-14]-An Invoice shall have the Invoice total amount with VAT (BT-112).",
    )
    def BR_14(self, ev):
        return bool(ev.nodes('cbc:TaxInclusiveAmount'))

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-15]-An Invoice shall have the Amount due for payment (BT-115).",
    )
    def BR_15(self, ev):
        return bool(ev.nodes('cbc:PayableAmount'))

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-10]-Sum of Invoice line net amount (BT-106) = Σ Invoice line net amount (BT-131).",
    )
    def BR_CO_10(self, ev):
        amount = ev.only(ev.nodes('cbc:LineExtensionAmount'))
        if amount is None:
            return False  # Comparing with an empty sequence is false.
        # sum(//(cac:InvoiceLine|cac:CreditNoteLine)/xs:decimal(cbc:LineExtensionAmount))
        lines_total = ev.decimal_sum(
            line_amount
            for line in ev.nodes('//cac:InvoiceLine') + ev.nodes('//cac:CreditNoteLine')
            for line_amount in ev.nodes('cbc:LineExtensionAmount', line)
        )
        return ev.to_decimal(amount) == ev.xpath_round(lines_total, 2)

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-11]-Sum of allowances on document level (BT-107) = Σ Document level allowance amount (BT-92).",
    )
    def BR_CO_11(self, ev):
        return self._check_allowance_charge_total(ev, ev.node, 'cbc:AllowanceTotalAmount', False)

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-12]-Sum of charges on document level (BT-108) = Σ Document level charge amount (BT-99).",
    )
    def BR_CO_12(self, ev):
        return self._check_allowance_charge_total(ev, ev.node, 'cbc:ChargeTotalAmount', True)

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-13]-Invoice total amount without VAT (BT-109) = Σ Invoice line net amount (BT-131) - Sum of "
                "allowances on document level (BT-107) + Sum of charges on document level (BT-108).",
    )
    def BR_CO_13(self, ev):
        tax_exclusive_amount = ev.only(ev.nodes('cbc:TaxExclusiveAmount'))
        line_extension_amount = ev.only(ev.nodes('cbc:LineExtensionAmount'))
        if tax_exclusive_amount is None or line_extension_amount is None:
            return False  # Comparing with an empty sequence is false.
        charge_total = ev.only(ev.nodes('cbc:ChargeTotalAmount'))
        allowance_total = ev.only(ev.nodes('cbc:AllowanceTotalAmount'))
        expected_amount = ev.to_decimal(line_extension_amount)
        if charge_total is None and allowance_total is None:
            return ev.to_decimal(tax_exclusive_amount) == expected_amount  # Not rounded.
        if charge_total is not None:
            expected_amount += ev.to_decimal(charge_total)
        if allowance_total is not None:
            expected_amount -= ev.to_decimal(allowance_total)
        return ev.to_decimal(tax_exclusive_amount) == ev.xpath_round(expected_amount, 2)

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-16]-Amount due for payment (BT-115) = Invoice total amount with VAT (BT-112) -Paid amount "
                "(BT-113) +Rounding amount (BT-114).",
    )
    def BR_CO_16(self, ev):
        payable_amount = ev.only(ev.nodes('cbc:PayableAmount'))
        tax_inclusive_amount = ev.only(ev.nodes('cbc:TaxInclusiveAmount'))
        if payable_amount is None or tax_inclusive_amount is None:
            return False  # Comparing with an empty sequence is false.
        # Each side is only rounded when the optional amount is present.
        amount_due = ev.to_decimal(payable_amount)
        if (rounding_amount := ev.only(ev.nodes('cbc:PayableRoundingAmount'))) is not None:
            amount_due = ev.xpath_round(amount_due - ev.to_decimal(rounding_amount), 2)
        expected_amount_due = ev.to_decimal(tax_inclusive_amount)
        if (prepaid_amount := ev.only(ev.nodes('cbc:PrepaidAmount'))) is not None:
            expected_amount_due = ev.xpath_round(expected_amount_due - ev.to_decimal(prepaid_amount), 2)
        return amount_due == expected_amount_due

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-09]-The allowed maximum number of decimals for the Sum of Invoice line net amount (BT-106) "
                "is 2.",
    )
    def BR_DEC_09(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:LineExtensionAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-10]-The allowed maximum number of decimals for the Sum of allowanced on document level "
                "(BT-107) is 2.",
    )
    def BR_DEC_10(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:AllowanceTotalAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-11]-The allowed maximum number of decimals for the Sum of charges on document level (BT-108) "
                "is 2.",
    )
    def BR_DEC_11(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:ChargeTotalAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-12]-The allowed maximum number of decimals for the Invoice total amount without VAT (BT-109) "
                "is 2.",
    )
    def BR_DEC_12(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:TaxExclusiveAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-14]-The allowed maximum number of decimals for the Invoice total amount with VAT (BT-112) is "
                "2.",
    )
    def BR_DEC_14(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:TaxInclusiveAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-16]-The allowed maximum number of decimals for the Paid amount (BT-113) is 2.",
    )
    def BR_DEC_16(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:PrepaidAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-17]-The allowed maximum number of decimals for the Rounding amount (BT-114) is 2.",
    )
    def BR_DEC_17(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:PayableRoundingAmount')

    @context(
        'cac:LegalMonetaryTotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-18]-The allowed maximum number of decimals for the Amount due for payment (BT-115) is 2.",
    )
    def BR_DEC_18(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:PayableAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-01]-An Invoice shall have a Specification identifier (BT-24).",
    )
    def BR_01(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:CustomizationID'))))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-02]-An Invoice shall have an Invoice number (BT-1).",
    )
    def BR_02(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:ID'))))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-03]-An Invoice shall have an Invoice issue date (BT-2).",
    )
    def BR_03(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:IssueDate'))))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-04]-An Invoice shall have an Invoice type code (BT-3).",
    )
    def BR_04(self, ev):
        return (
            bool(ev.normalize_space(ev.only(ev.nodes('cbc:InvoiceTypeCode'))))
            or bool(ev.normalize_space(ev.only(ev.nodes('cbc:CreditNoteTypeCode'))))
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-05]-An Invoice shall have an Invoice currency code (BT-5).",
    )
    def BR_05(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:DocumentCurrencyCode'))))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-06]-An Invoice shall contain the Seller name (BT-27).",
    )
    def BR_06(self, ev):
        name = ev.only(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName'))
        return bool(ev.normalize_space(name))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-07]-An Invoice shall contain the Buyer name (BT-44).",
    )
    def BR_07(self, ev):
        name = ev.only(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName'))
        return bool(ev.normalize_space(name))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-08]-An Invoice shall contain the Seller postal address.",
    )
    def BR_08(self, ev):
        return bool(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-10]-An Invoice shall contain the Buyer postal address (BG-8).",
    )
    def BR_10(self, ev):
        return bool(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PostalAddress'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL, message="[BR-16]-An Invoice shall have at least one Invoice line (BG-25)",
    )
    def BR_16(self, ev):
        return bool(ev.nodes('cac:InvoiceLine')) or bool(ev.nodes('cac:CreditNoteLine'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-53]-If the VAT accounting currency code (BT-6) is present, then the Invoice total VAT amount in "
                "accounting currency (BT-111) shall be provided.",
    )
    def BR_53(self, ev):
        tax_currency_codes = ev.nodes('cbc:TaxCurrencyCode')
        if not tax_currency_codes:
            return True
        tax_amount_currencies = set(ev.nodes('//cac:TaxTotal/cbc:TaxAmount/@currencyID'))
        return all(ev.string_value(code) in tax_amount_currencies for code in tax_currency_codes)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-CO-03]-Value added tax point date (BT-7) and Value added tax point date code (BT-8) are mutually "
                "exclusive.",
    )
    def BR_CO_03(self, ev):
        return (
            not ev.nodes('cbc:TaxPointDate')
            or not ev.nodes('cac:InvoicePeriod/cbc:DescriptionCode')
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-CO-15]-Invoice total amount with VAT (BT-112) = Invoice total amount without VAT (BT-109) + "
                "Invoice total VAT amount (BT-110).",
    )
    def BR_CO_15(self, ev):
        for currency_code in ev.nodes('cbc:DocumentCurrencyCode'):
            currency = ev.string_value(currency_code)
            tax_amounts = [
                tax_amount
                for tax_amount in ev.nodes('cac:TaxTotal/cbc:TaxAmount')
                if ev.attr('currencyID', tax_amount) == currency
            ]
            if len(tax_amounts) != 1:
                return False
            tax_exclusive_amount = ev.only(ev.nodes('cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount'))
            if tax_exclusive_amount is None:
                return False  # Comparing with an empty sequence is false.
            expected_amount = ev.xpath_round(ev.to_decimal(tax_exclusive_amount) + ev.to_decimal(tax_amounts[0]), 2)
            if not any(
                ev.to_decimal(tax_inclusive_amount) == expected_amount
                for tax_inclusive_amount in ev.nodes('cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount')
            ):
                return False
        return True

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-CO-18]-An Invoice shall at least have one VAT breakdown group (BG-23).",
    )
    def BR_CO_18(self, ev):
        return bool(ev.nodes('cac:TaxTotal/cac:TaxSubtotal'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-DEC-13]-The allowed maximum number of decimals for the Invoice total VAT amount (BT-110) is 2.",
    )
    def BR_DEC_13(self, ev):
        return self._has_tax_amount_at_most_two_decimals(ev, ev.node, 'cbc:DocumentCurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-DEC-15]-The allowed maximum number of decimals for the Invoice total VAT amount in accounting "
                "currency (BT-111) is 2.",
    )
    def BR_DEC_15(self, ev):
        return self._has_tax_amount_at_most_two_decimals(ev, ev.node, 'cbc:TaxCurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-B-01]-An Invoice where the VAT category code (BT-151, BT-95 or BT-102) is “Split payment” shall "
                "be a domestic Italian invoice.",
    )
    def BR_B_01(self, ev):
        return (
            not ev.xpath(ev.node, "//cac:TaxCategory/cbc:ID = 'B' or //cac:ClassifiedTaxCategory/cbc:ID = 'B'")
            or not ev.xpath(ev.node, "//cbc:IdentificationCode != 'IT'")
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-B-02]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95, BT-118 or BT-102) is "
                "“Split payment\" shall not contain an invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95, BT-118 or BT-102) is "
                "“Standard rated”.",
    )
    def BR_B_02(self, ev):
        return not self._has_vat_category_code(ev, ev.node, 'B') or not self._has_vat_category_code(ev, ev.node, 'S')

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-21]-Each Invoice line (BG-25) shall have an Invoice line identifier (BT-126).",
    )
    def BR_21(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:ID'))))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-22]-Each Invoice line (BG-25) shall have an Invoiced quantity (BT-129).",
    )
    def BR_22(self, ev):
        return (
            bool(ev.nodes('cbc:InvoicedQuantity'))
            or bool(ev.nodes('cbc:CreditedQuantity'))
        )

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-23]-An Invoice line (BG-25) shall have an Invoiced quantity unit of measure code (BT-130).",
    )
    def BR_23(self, ev):
        return bool(ev.nodes('cbc:InvoicedQuantity/@unitCode')) or bool(ev.nodes('cbc:CreditedQuantity/@unitCode'))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-24]-Each Invoice line (BG-25) shall have an Invoice line net amount (BT-131).",
    )
    def BR_24(self, ev):
        return bool(ev.nodes('cbc:LineExtensionAmount'))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL, message="[BR-25]-Each Invoice line (BG-25) shall contain the Item name (BT-153).",
    )
    def BR_25(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:Item/cbc:Name'))))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-26]-Each Invoice line (BG-25) shall contain the Item net price (BT-146).",
    )
    def BR_26(self, ev):
        return bool(ev.nodes('cac:Price/cbc:PriceAmount'))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL, message="[BR-27]-The Item net price (BT-146) shall NOT be negative.",
    )
    def BR_27(self, ev):
        return _is_not_negative(ev.nodes('cac:Price/cbc:PriceAmount'))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL, message="[BR-28]-The Item gross price (BT-148) shall NOT be negative.",
    )
    def BR_28(self, ev):
        base_amounts = ev.nodes('cac:Price/cac:AllowanceCharge/cbc:BaseAmount')
        return not base_amounts or _is_not_negative(base_amounts)

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-CO-04]-Each Invoice line (BG-25) shall be categorized with an Invoiced item VAT category code "
                "(BT-151).",
    )
    def BR_CO_04(self, ev):
        return self._exists_in_vat_scheme(ev, ev.node, 'cac:Item/cac:ClassifiedTaxCategory', 'cbc:ID')

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_MODEL,
        message="[BR-DEC-23]-The allowed maximum number of decimals for the Invoice line net amount (BT-131) is 2.",
    )
    def BR_DEC_23(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:LineExtensionAmount')

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-41]-Each Invoice line allowance (BG-27) shall have an Invoice line allowance amount (BT-136).",
    )
    def BR_41(self, ev):
        return bool(ev.nodes('cbc:Amount'))

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-42]-Each Invoice line allowance (BG-27) shall have an Invoice line allowance reason (BT-139) or "
                "an Invoice line allowance reason code (BT-140).",
    )
    def BR_42(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-CO-07]-Invoice line allowance reason code (BT-140) and Invoice line allowance reason (BT-139) "
                "shall indicate the same type of allowance reason.",
    )
    def BR_CO_07(self, ev):
        return True

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-CO-23]-Each Invoice line allowance (BG-27) shall contain an Invoice line allowance reason "
                "(BT-139) or an Invoice line allowance reason code (BT-140), or both.",
    )
    def BR_CO_23(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-24]-The allowed maximum number of decimals for the Invoice line allowance amount (BT-136) is "
                "2.",
    )
    def BR_DEC_24(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:Amount')

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-25]-The allowed maximum number of decimals for the Invoice line allowance base amount "
                "(BT-137) is 2.",
    )
    def BR_DEC_25(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:BaseAmount')

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-43]-Each Invoice line charge (BG-28) shall have an Invoice line charge amount (BT-141).",
    )
    def BR_43(self, ev):
        return bool(ev.nodes('cbc:Amount'))

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-44]-Each Invoice line charge shall have an Invoice line charge reason or an invoice line "
                "allowance reason code.",
    )
    def BR_44(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-CO-08]-Invoice line charge reason code (BT-145) and Invoice line charge reason (BT-144) shall "
                "indicate the same type of charge reason.",
    )
    def BR_CO_08(self, ev):
        return True

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-CO-24]-Each Invoice line charge (BG-28) shall contain an Invoice line charge reason (BT-144) or "
                "an Invoice line charge reason code (BT-145), or both.",
    )
    def BR_CO_24(self, ev):
        return self._has_reason(ev, ev.node)

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-27]-The allowed maximum number of decimals for the Invoice line charge amount (BT-141) is 2.",
    )
    def BR_DEC_27(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:Amount')

    @context(
        "//cac:InvoiceLine/cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']] | //cac:CreditNoteLine/cac:AllowanceCharge[cbc:ChargeIndicator"
        "[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_MODEL,
        message="[BR-DEC-28]-The allowed maximum number of decimals for the Invoice line charge base amount (BT-142) "
                "is 2.",
    )
    def BR_DEC_28(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:BaseAmount')

    @context(
        'cac:InvoiceLine/cac:InvoicePeriod | cac:CreditNoteLine/cac:InvoicePeriod',
        pattern=UBL_MODEL,
        message="[BR-30]-If both Invoice line period start date (BT-134) and Invoice line period end date (BT-135) "
                "are given then the Invoice line period end date (BT-135) shall be later or equal to the Invoice line "
                "period start date (BT-134).",
    )
    def BR_30(self, ev):
        return self._is_valid_period(ev, ev.node)

    @context(
        'cac:InvoiceLine/cac:InvoicePeriod | cac:CreditNoteLine/cac:InvoicePeriod',
        pattern=UBL_MODEL,
        message="[BR-CO-20]-If Invoice line period (BG-26) is used, the Invoice line period start date (BT-134) or "
                "the Invoice line period end date (BT-135) shall be filled, or both.",
    )
    def BR_CO_20(self, ev):
        return bool(ev.nodes('cbc:StartDate')) or bool(ev.nodes('cbc:EndDate'))

    # Thanks to the first-match semantics, the periods of the lines are not checked by the rules below.

    @context(
        'cac:InvoicePeriod',
        pattern=UBL_MODEL,
        message="[BR-29]-If both Invoicing period start date (BT-73) and Invoicing period end date (BT-74) are given "
                "then the Invoicing period end date (BT-74) shall be later or equal to the Invoicing period start "
                "date (BT-73).",
    )
    def BR_29(self, ev):
        return self._is_valid_period(ev, ev.node)

    @context(
        'cac:InvoicePeriod',
        pattern=UBL_MODEL,
        message="[BR-CO-19]-If Invoicing period (BG-14) is used, the Invoicing period start date (BT-73) or the "
                "Invoicing period end date (BT-74) shall be filled, or both.",
    )
    def BR_CO_19(self, ev):
        # The conditions on the dates in the last part of the Schematron test are redundant:
        # or (exists(cbc:DescriptionCode) and not(exists(cbc:StartDate)) and not(exists(cbc:EndDate)))
        return (
            bool(ev.nodes('cbc:StartDate'))
            or bool(ev.nodes('cbc:EndDate'))
            or bool(ev.nodes('cbc:DescriptionCode'))
        )

    @context(
        '//cac:AdditionalItemProperty',
        pattern=UBL_MODEL,
        message="[BR-54]-Each Item attribute (BG-32) shall contain an Item attribute name (BT-160) and an Item "
                "attribute value (BT-161).",
    )
    def BR_54(self, ev):
        return bool(ev.nodes('cbc:Name')) and bool(ev.nodes('cbc:Value'))

    @context(
        'cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode'
        ' | cac:CreditNoteLine/cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode',
        pattern=UBL_MODEL,
        message="[BR-65]-The Item classification identifier (BT-158) shall have a Scheme identifier.",
    )
    def BR_65(self, ev):
        return bool(ev.nodes('@listID'))

    @context(
        'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cbc:ID'
        ' | cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cbc:ID',
        pattern=UBL_MODEL,
        message="[BR-64]-The Item standard identifier (BT-157) shall have a Scheme identifier.",
    )
    def BR_64(self, ev):
        return bool(ev.nodes('@schemeID'))

    @context(
        '/ubl:Invoice/cbc:Note | /cn:CreditNote/cbc:Note',
        pattern=UBL_MODEL,
        message="[BR-CL-08]-Invoiced note subject code shall be coded using UNCL4451",
    )
    def BR_CL_08(self, ev):
        # The subject code is the text between the first two '#': substring-before(substring-after(., '#'), '#').
        text = ev.string_value(ev.node)
        if '#' not in text:
            return True
        code, separator, _rest = text.partition('#')[2].partition('#')
        if not separator or len(code) != 3:
            return True
        return code in TEXT_SUBJECT_CODES_STRING

    @context(
        'cac:PayeeParty',
        pattern=UBL_MODEL,
        message="[BR-17]-The Payee name (BT-59) shall be provided in the Invoice, if the Payee (BG-10) is different "
                "from the Seller (BG-4)",
    )
    def BR_17(self, ev):
        names = {ev.string_value(name) for name in ev.nodes('cac:PartyName/cbc:Name')}
        if not names:
            return False
        seller_names = ev.nodes('../cac:AccountingSupplierParty/cac:Party/cac:PartyName/cbc:Name')
        if any(ev.string_value(seller_name) in names for seller_name in seller_names):
            return False
        identifiers = {ev.string_value(identifier) for identifier in ev.nodes('cac:PartyIdentification/cbc:ID')}
        seller_ids = ev.nodes('../cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID')
        return not any(ev.string_value(seller_id) in identifiers for seller_id in seller_ids)

    @context(
        "cac:PaymentMeans[cbc:PaymentMeansCode='30' or cbc:PaymentMeansCode='58']/cac:PayeeFinancialAccount",
        pattern=UBL_MODEL,
        message="[BR-50]-A Payment account identifier (BT-84) shall be present if Credit transfer (BG-17) information "
                "is provided in the Invoice.",
    )
    def BR_50(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cbc:ID'))))

    @context(
        'cac:PaymentMeans',
        pattern=UBL_MODEL,
        message="[BR-49]-A Payment instruction (BG-16) shall specify the Payment means type code (BT-81).",
    )
    def BR_49(self, ev):
        return bool(ev.nodes('cbc:PaymentMeansCode'))

    @context(
        'cac:PaymentMeans',
        pattern=UBL_MODEL,
        message="[BR-61]-If the Payment means type code (BT-81) means SEPA credit transfer, Local credit transfer or "
                "Non-SEPA international credit transfer, the Payment account identifier (BT-84) shall be present.",
    )
    def BR_61(self, ev):
        return (
            ev.normalize_space(ev.only(ev.nodes('cbc:PaymentMeansCode'))) not in ('30', '58')
            or bool(ev.nodes('cac:PayeeFinancialAccount/cbc:ID'))
        )

    @context(
        'cac:BillingReference',
        pattern=UBL_MODEL,
        message="[BR-55]-Each Preceding Invoice reference (BG-3) shall contain a Preceding Invoice reference (BT-25).",
    )
    def BR_55(self, ev):
        return bool(ev.nodes('cac:InvoiceDocumentReference/cbc:ID'))

    @context(
        'cac:AccountingSupplierParty',
        pattern=UBL_MODEL,
        message="[BR-CO-26]-In order for the buyer to automatically identify a supplier, the Seller identifier "
                "(BT-29), the Seller legal registration identifier (BT-30) and/or the Seller VAT identifier (BT-31) "
                "shall be present.",
    )
    def BR_CO_26(self, ev):
        return (
            self._exists_in_vat_scheme(ev, ev.node, 'cac:Party/cac:PartyTaxScheme', 'cbc:CompanyID')
            or any(
                ev.attr('schemeID', identifier) != 'SEPA'
                for identifier in ev.nodes('cac:Party/cac:PartyIdentification/cbc:ID')
            )
            or bool(ev.nodes('cac:Party/cac:PartyLegalEntity/cbc:CompanyID'))
        )

    @context(
        'cac:AccountingSupplierParty/cac:Party/cbc:EndpointID',
        pattern=UBL_MODEL,
        message="[BR-62]-The Seller electronic address (BT-34) shall have a Scheme identifier.",
    )
    def BR_62(self, ev):
        return bool(ev.nodes('@schemeID'))

    @context(
        'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress',
        pattern=UBL_MODEL,
        message="[BR-09]-The Seller postal address (BG-5) shall contain a Seller country code (BT-40).",
    )
    def BR_09(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:Country/cbc:IdentificationCode'))))

    @context(
        'cac:TaxRepresentativeParty',
        pattern=UBL_MODEL,
        message="[BR-18]-The Seller tax representative name (BT-62) shall be provided in the Invoice, if the Seller "
                "(BG-4) has a Seller tax representative party (BG-11)",
    )
    def BR_18(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:PartyName/cbc:Name'))))

    @context(
        'cac:TaxRepresentativeParty',
        pattern=UBL_MODEL,
        message="[BR-19]-The Seller tax representative postal address (BG-12) shall be provided in the Invoice, if "
                "the Seller (BG-4) has a Seller tax representative party (BG-11).",
    )
    def BR_19(self, ev):
        return bool(ev.nodes('cac:PostalAddress'))

    @context(
        'cac:TaxRepresentativeParty',
        pattern=UBL_MODEL,
        message="[BR-56]-Each Seller tax representative party (BG-11) shall have a Seller tax representative VAT "
                "identifier (BT-63).",
    )
    def BR_56(self, ev):
        return self._exists_in_vat_scheme(ev, ev.node, 'cac:PartyTaxScheme', 'cbc:CompanyID')

    @context(
        'cac:TaxRepresentativeParty/cac:PostalAddress',
        pattern=UBL_MODEL,
        message="[BR-20]-The Seller tax representative postal address (BG-12) shall contain a Tax representative "
                "country code (BT-69), if the Seller (BG-4) has a Seller tax representative party (BG-11).",
    )
    def BR_20(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:Country/cbc:IdentificationCode'))))

    @context(
        '/ubl:Invoice/cac:TaxTotal | /cn:CreditNote/cac:TaxTotal',
        pattern=UBL_MODEL,
        message="[BR-CO-14]-Invoice total VAT amount (BT-110) = Σ VAT category tax amount (BT-117).",
    )
    def BR_CO_14(self, ev):
        if not ev.nodes('cac:TaxSubtotal'):
            return True
        tax_amount = ev.only(ev.nodes('cbc:TaxAmount'))
        if tax_amount is None:
            return False  # Comparing with an empty sequence is false.
        subtotals_tax_amount = ev.decimal_sum(ev.nodes('cac:TaxSubtotal/cbc:TaxAmount'))
        return ev.to_decimal(tax_amount) == ev.xpath_round(subtotals_tax_amount, 2)

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-45]-Each VAT breakdown (BG-23) shall have a VAT category taxable amount (BT-116).",
    )
    def BR_45(self, ev):
        return bool(ev.nodes('cbc:TaxableAmount'))

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-46]-Each VAT breakdown (BG-23) shall have a VAT category tax amount (BT-117).",
    )
    def BR_46(self, ev):
        return bool(ev.nodes('cbc:TaxAmount'))

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-47]-Each VAT breakdown (BG-23) shall be defined through a VAT category code (BT-118).",
    )
    def BR_47(self, ev):
        return self._exists_in_vat_scheme(ev, ev.node, 'cac:TaxCategory', 'cbc:ID')

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-48]-Each VAT breakdown (BG-23) shall have a VAT category rate (BT-119), except if the Invoice is "
                "not subject to VAT.",
    )
    def BR_48(self, ev):
        vat_categories = self._vat_categories(ev, ev.node, 'cac:TaxCategory')
        return (
            any(bool(ev.nodes('cbc:Percent', category)) for category in vat_categories)
            or any(ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) == 'O' for category in vat_categories)
        )

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-CO-17]-VAT category tax amount (BT-117) = VAT category taxable amount (BT-116) x (VAT category "
                "rate (BT-119) / 100), rounded to two decimals.",
    )
    def BR_CO_17(self, ev):
        # round() and the arithmetic raise an error for more than one percent.
        percent = next((
            percent
            for category in self._vat_categories(ev, ev.node, 'cac:TaxCategory')
            for percent in ev.nodes('cbc:Percent', category)
        ), None)
        tax_amount = ev.only(ev.nodes('cbc:TaxAmount'))
        if tax_amount is None:
            return False  # Comparing with an empty sequence is false.
        if percent is None or ev.xpath_round(ev.to_decimal(percent)) == 0:
            return ev.xpath_round(ev.to_decimal(tax_amount)) == 0
        taxable_amount = ev.only(ev.nodes('cbc:TaxableAmount'))
        if taxable_amount is None:
            return False  # Comparing with an empty sequence is false.
        expected_tax_amount = ev.xpath_round(abs(ev.to_decimal(taxable_amount)) * (ev.to_decimal(percent) / 100), 2)
        tax_amount_value = abs(ev.to_decimal(tax_amount))
        return tax_amount_value - 1 < expected_tax_amount < tax_amount_value + 1

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-19]-The allowed maximum number of decimals for the VAT category taxable amount (BT-116) is 2.",
    )
    def BR_DEC_19(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:TaxableAmount')

    @context(
        'cac:TaxTotal/cac:TaxSubtotal',
        pattern=UBL_MODEL,
        message="[BR-DEC-20]-The allowed maximum number of decimals for the VAT category tax amount (BT-117) is 2.",
    )
    def BR_DEC_20(self, ev):
        return self._has_at_most_two_decimals(ev, ev.node, 'cbc:TaxAmount')

    @context(
        "//cac:PartyTaxScheme[cac:TaxScheme[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-CO-09]-The Seller VAT identifier (BT-31), the Seller tax representative VAT identifier (BT-63) "
                "and the Buyer VAT identifier (BT-48) shall have a prefix in accordance with ISO code ISO 3166-1 "
                "alpha-2 by which the country of issue may be identified. Nevertheless, Greece may use the prefix "
                "‘EL’.",
    )
    def BR_CO_09(self, ev):
        # substring(cbc:CompanyID, 1, 2) is '' when there is no cbc:CompanyID, and contains() is then true.
        return ev.string_value(ev.only(ev.nodes('cbc:CompanyID')))[:2] in VAT_COUNTRY_PREFIXES_STRING

    # -----------------------------------------------------------------------------------------------------------------
    # Pattern UBL-model: rules specific to a VAT category (BR-S-*, BR-Z-*, BR-E-*, ...).
    #
    # The rules of the categories follow the same template, with variations in the tests:
    # - -01 to -04 (and BR-IC-11, BR-IC-12, BR-O-11 to BR-O-14), on the root: the use of the category requires a VAT
    #   breakdown of the category and some party identifiers;
    # - -05 to -07: the rate of the lines, allowances and charges of the category;
    # - -08 to -10: the taxable amount, tax amount and exemption reason of the VAT breakdown of the category.
    # -----------------------------------------------------------------------------------------------------------------

    # -------------------------------------------------------------------------
    # Helpers of the rules on the root
    # -------------------------------------------------------------------------

    def _has_vat_scheme(self, ev, categories):
        """ exists(<categories>[cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT']) """
        return any(self._is_vat_scheme(ev, category) for category in categories)

    def _categories(self, ev, path, code):
        """ <path>[normalize-space(cbc:ID) = <code>], <path> being relative to the root or starting with '//' """
        return [
            category
            for category in ev.nodes(path, ev.root)
            if ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) == code
        ]

    def _vat_category_ids(self, ev, path, code):
        """ <path>[cac:TaxScheme/normalize-space(upper-case(cbc:ID))='VAT']/cbc:ID[normalize-space(.) = <code>] """
        return [
            category_id
            for category in ev.nodes(path, ev.root)
            for category_id in ev.nodes('cbc:ID', category)
            if ev.normalize_space(category_id) == code and self._is_vat_scheme(ev, category)
        ]

    def _check_unique_vat_breakdown(self, ev, code):
        """ BR-AE-01, BR-E-01, BR-G-01, BR-IC-01, BR-O-01, BR-Z-01:
        ((exists(//cac:TaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>])
        or exists(//cac:ClassifiedTaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>]))
        and (count(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>]) = 1))
        or (not(//cac:TaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>])
        and not(//cac:ClassifiedTaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>]))
        """
        is_used = (
            bool(self._vat_category_ids(ev, '//cac:TaxCategory', code))
            or bool(self._vat_category_ids(ev, '//cac:ClassifiedTaxCategory', code))
        )
        breakdown_ids = self._vat_category_ids(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', code)
        return (is_used and len(breakdown_ids) == 1) or not is_used

    def _has_vat_breakdown_id(self, ev, code):
        """ exists(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[VAT]/cbc:ID[normalize-space(.) = <code>]) """
        return bool(self._vat_category_ids(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', code))

    def _uses_line_category(self, ev, code):
        """ exists(//cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = <code>][VAT]) """
        return self._has_vat_scheme(ev, self._categories(ev, '//cac:ClassifiedTaxCategory', code))

    def _uses_allowance_charge_category(self, ev, code, charge_indicator, document_level=False, exact_id=False):
        """ exists(//cac:AllowanceCharge[cbc:ChargeIndicator = <charge_indicator>]
                   /cac:TaxCategory[normalize-space(cbc:ID) = <code>][VAT])

        :param document_level: only check the document level allowances/charges ((/ubl:Invoice|/cn:CreditNote)/...).
        :param exact_id: the test is [cbc:ID = <code>] instead of [normalize-space(cbc:ID) = <code>].
        """
        path = 'cac:AllowanceCharge/cac:TaxCategory' if document_level else '//cac:AllowanceCharge/cac:TaxCategory'
        if exact_id:
            categories = [category for category in ev.nodes(path, ev.root) if self._has_exact_id(ev, category, code)]
        else:
            categories = self._categories(ev, path, code)
        # The charge indicator of the allowance/charge (..) is checked last: when it is invalid, Saxon raises an error
        # anyway (it checks it first, on every allowance/charge until the first match).
        return any(
            self._is_vat_scheme(ev, category) and self._is_charge(ev, ev.only(ev.nodes('..', category)), charge_indicator)
            for category in categories
        )

    def _uses_category_in_allowance_charges_or_lines(self, ev, code):
        """ (count(//cac:AllowanceCharge/cac:TaxCategory[normalize-space(cbc:ID) = <code>][VAT])
        + count(//cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = <code>][VAT])) > 0
        """
        return (
            self._has_vat_scheme(ev, self._categories(ev, '//cac:AllowanceCharge/cac:TaxCategory', code))
            or self._uses_line_category(ev, code)
        )

    def _has_exact_id(self, ev, category, code):
        """ [cbc:ID = <code>]: without normalization """
        return any(ev.string_value(category_id) == code for category_id in ev.nodes('cbc:ID', category))

    def _has_vat_breakdown_exact_id(self, ev, code, vat_scheme):
        """ count(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[cbc:ID = <code>][VAT if vat_scheme]) > 0 """
        return any(
            self._has_exact_id(ev, category, code) and (not vat_scheme or self._is_vat_scheme(ev, category))
            for category in ev.nodes('cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', ev.root)
        )

    def _has_other_vat_category(self, ev, path, code):
        """ exists(<path>[normalize-space(cbc:ID) != <code>][VAT]) """
        return any(
            ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) != code and self._is_vat_scheme(ev, category)
            for category in ev.nodes(path, ev.root)
        )

    def _uses_other_allowance_charge_category(self, ev, code, charge_indicator):
        """ exists(//cac:AllowanceCharge[cbc:ChargeIndicator = <charge_indicator>]
                   /cac:TaxCategory[normalize-space(cbc:ID) != <code>][VAT])
        """
        return any(
            self._is_charge(ev, allowance_charge, charge_indicator)
            and any(
                ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) != code and self._is_vat_scheme(ev, category)
                for category in ev.nodes('cac:TaxCategory', allowance_charge)
            )
            for allowance_charge in ev.nodes('//cac:AllowanceCharge')
        )

    def _has_company_id(self, ev, path, vat_scheme):
        """ exists(<path>[cac:TaxScheme/(normalize-space(upper-case(cbc:ID)) = 'VAT')]/cbc:CompanyID), or without the
        predicate if not ``vat_scheme``.
        """
        return any(
            bool(ev.nodes('cbc:CompanyID', node)) and (not vat_scheme or self._is_vat_scheme(ev, node))
            for node in ev.nodes(path, ev.root)
        )

    def _has_seller_tax_identifier(self, ev, vat_scheme=False):
        """ exists(//cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID)
        or exists(//cac:TaxRepresentativeParty/cac:PartyTaxScheme[VAT]/cbc:CompanyID)

        With ``vat_scheme``, the tax scheme of the seller must be VAT too.
        """
        return (
            self._has_company_id(ev, '//cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme', vat_scheme)
            or self._has_company_id(ev, '//cac:TaxRepresentativeParty/cac:PartyTaxScheme', True)
        )

    def _has_buyer_vat_identifier(self, ev):
        """ exists(//cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[VAT]/cbc:CompanyID) """
        return self._has_company_id(ev, '//cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme', True)

    def _has_reverse_charge_identifiers(self, ev):
        """ The party identifiers required by BR-AE-02, BR-AE-03 and BR-AE-04: <seller tax identifier> and
        (exists(//cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[VAT]/cbc:CompanyID)
        or exists(//cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID))
        """
        return self._has_seller_tax_identifier(ev) and (
            self._has_buyer_vat_identifier(ev)
            or self._has_company_id(ev, '//cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity', False)
        )

    def _has_intra_community_identifiers(self, ev):
        """ The party identifiers required by BR-IC-02, BR-IC-03 and BR-IC-04: seller and buyer VAT identifiers. """
        return self._has_seller_tax_identifier(ev, vat_scheme=True) and self._has_buyer_vat_identifier(ev)

    def _has_no_vat_identifier(self, ev):
        """ The condition of BR-O-02, BR-O-03 and BR-O-04: no seller, tax representative or buyer VAT identifier. """
        return not (self._has_seller_tax_identifier(ev, vat_scheme=True) or self._has_buyer_vat_identifier(ev))

    # -------------------------------------------------------------------------
    # Helpers of the rules on the VAT breakdown (context: /*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory, so that
    # ../../.. is the root)
    # -------------------------------------------------------------------------

    def _category_lines(self, ev, line_path, code, rate=None):
        """ <line_path>[cac:Item/cac:ClassifiedTaxCategory/normalize-space(cbc:ID) = <code>]
                       [cac:Item/cac:ClassifiedTaxCategory/xs:decimal(cbc:Percent) = $rate]

        :param line_path: the path of the lines from the root: 'cac:InvoiceLine' for ../../../cac:InvoiceLine, or
            '//cac:InvoiceLine' (the same with cac:CreditNoteLine).
        :param rate: the rate to check, if any.
        """
        lines = [
            line
            for line in ev.nodes(line_path, ev.root)
            if any(
                ev.normalize_space(ev.only(ev.nodes('cbc:ID', category))) == code
                for category in ev.nodes('cac:Item/cac:ClassifiedTaxCategory', line)
            )
        ]
        if rate is None:
            return lines
        # The lines of a category mostly have the same rates: the result of the rate predicate is cached by their text.
        rate_matches = {}
        lines_of_rate = []
        for line in lines:
            percents = tuple(
                ev.string_value(percent) for percent in ev.nodes('cac:Item/cac:ClassifiedTaxCategory/cbc:Percent', line)
            )
            matches = rate_matches.get(percents)
            if matches is None:
                matches = rate_matches[percents] = any(ev.to_decimal(percent) == rate for percent in percents)
            if matches:
                lines_of_rate.append(line)
        return lines_of_rate

    def _document_allowance_charges_total(self, ev, code, charge_indicator, rate=None):
        """ sum(../../../cac:AllowanceCharge[cbc:ChargeIndicator = <charge_indicator>]
                [cac:TaxCategory/normalize-space(cbc:ID) = <code>][cac:TaxCategory/xs:decimal(cbc:Percent) = $rate]
                /xs:decimal(cbc:Amount))
        """
        return ev.decimal_sum(
            amount
            for allowance_charge in ev.nodes('cac:AllowanceCharge', ev.root)
            if self._is_charge(ev, allowance_charge, charge_indicator)
            and self._has_category(ev, allowance_charge, 'cac:TaxCategory', code, rate)
            for amount in ev.nodes('cbc:Amount', allowance_charge)
        )

    def _expected_taxable_amount(self, ev, lines, code, rate=None):
        """ sum(<lines>/xs:decimal(cbc:LineExtensionAmount)) + <document level charges> - <document level allowances>
        (of the category, and of the rate if given)
        """
        lines_total = ev.decimal_sum(amount for line in lines for amount in ev.nodes('cbc:LineExtensionAmount', line))
        return (
            lines_total
            + self._document_allowance_charges_total(ev, code, True, rate)
            - self._document_allowance_charges_total(ev, code, False, rate)
        )

    def _check_vat_breakdown_taxable_amount(self, ev, tax_category, code):
        """ BR-AE-08, BR-E-08, BR-G-08, BR-IC-08, BR-O-08, BR-Z-08:
        (exists(//cac:InvoiceLine) and (xs:decimal(../cbc:TaxableAmount) = <expected taxable amount>))
        or (exists(//cac:CreditNoteLine) and (xs:decimal(../cbc:TaxableAmount) = <expected taxable amount>))
        """
        taxable_amount = ev.only(ev.nodes('../cbc:TaxableAmount', tax_category))
        if taxable_amount is None:
            return False  # Comparing with an empty sequence is false.
        for line_path in ('cac:InvoiceLine', 'cac:CreditNoteLine'):
            if ev.nodes(f'//{line_path}') and ev.to_decimal(taxable_amount) == self._expected_taxable_amount(
                ev, self._category_lines(ev, line_path, code), code,
            ):
                return True
        return False

    def _check_vat_breakdown_taxable_amount_per_rate(self, ev, tax_category, code, category_used=False):
        """ BR-S-08, BR-AF-08, BR-AG-08: every $rate in xs:decimal(cbc:Percent) satisfies
        ((exists(//cac:InvoiceLine) and (../xs:decimal(cbc:TaxableAmount - 1) < <expected taxable amount>)
        and (../xs:decimal(cbc:TaxableAmount + 1) > <expected taxable amount>))
        or (the same with the credit note lines)

        :param category_used: (BR-S-08) instead of exists(//cac:InvoiceLine), the condition is
            (exists(//cac:InvoiceLine[<category and rate>]) or exists(//cac:AllowanceCharge[<category and rate>]))
        """
        percent = ev.only(ev.nodes('cbc:Percent', tax_category))
        if percent is None:
            return True  # every $rate in () satisfies ...
        rate = ev.to_decimal(percent)
        taxable_amount = ev.only(ev.nodes('../cbc:TaxableAmount', tax_category))
        if taxable_amount is None:
            return False  # Comparing with an empty sequence is false.

        has_allowance_charge = None
        for line_path in ('cac:InvoiceLine', 'cac:CreditNoteLine'):
            lines = self._category_lines(ev, line_path, code, rate)
            if category_used:
                # The lines of ../../../cac:InvoiceLine[...] are also in //cac:InvoiceLine[...].
                if not lines and not self._category_lines(ev, f'//{line_path}', code, rate):
                    if has_allowance_charge is None:
                        has_allowance_charge = any(
                            self._has_category(ev, allowance_charge, 'cac:TaxCategory', code, rate)
                            for allowance_charge in ev.nodes('//cac:AllowanceCharge')
                        )
                    if not has_allowance_charge:
                        continue
            elif not ev.nodes(f'//{line_path}'):
                continue
            lower_bound, upper_bound = _taxable_amount_bounds(taxable_amount)
            if lower_bound < self._expected_taxable_amount(ev, lines, code, rate) < upper_bound:
                return True
        return False

    def _check_vat_breakdown_tax_amount(self, ev, tax_category):
        """ BR-S-09, BR-AF-09, BR-AG-09: (abs(xs:decimal(../cbc:TaxAmount)) - 1 < <expected>)
        and (abs(xs:decimal(../cbc:TaxAmount)) + 1 > <expected>), where <expected> is
        round((abs(xs:decimal(../cbc:TaxableAmount)) * (xs:decimal(cbc:Percent) div 100)) * 10 * 10) div 100
        """
        tax_amount = ev.only(ev.nodes('../cbc:TaxAmount', tax_category))
        taxable_amount = ev.only(ev.nodes('../cbc:TaxableAmount', tax_category))
        percent = ev.only(ev.nodes('cbc:Percent', tax_category))
        if tax_amount is None or taxable_amount is None or percent is None:
            return False  # Comparing with an empty sequence is false.
        tax_amount_value = abs(ev.to_decimal(tax_amount))
        expected_tax_amount = ev.xpath_round(abs(ev.to_decimal(taxable_amount)) * (ev.to_decimal(percent) / 100), 2)
        return tax_amount_value - 1 < expected_tax_amount < tax_amount_value + 1

    def _has_zero_vat_breakdown_tax_amount(self, ev, tax_category):
        """ xs:decimal(../cbc:TaxAmount) = 0 """
        tax_amount = ev.only(ev.nodes('../cbc:TaxAmount', tax_category))
        return tax_amount is not None and ev.to_decimal(tax_amount) == 0

    def _has_tax_exemption_reason(self, ev, tax_category):
        """ exists(cbc:TaxExemptionReason) or exists(cbc:TaxExemptionReasonCode) """
        return (
            bool(ev.nodes('cbc:TaxExemptionReason', tax_category))
            or bool(ev.nodes('cbc:TaxExemptionReasonCode', tax_category))
        )

    # -------------------------------------------------------------------------
    # Helpers of the rules on the rates
    # -------------------------------------------------------------------------

    def _has_zero_vat_rate(self, ev, tax_category):
        """ xs:decimal(cbc:Percent) = 0 """
        percent = ev.only(ev.nodes('cbc:Percent', tax_category))
        return percent is not None and ev.to_decimal(percent) == 0

    def _has_positive_vat_rate(self, ev, tax_category, or_zero=False):
        """ (cbc:Percent) > 0, or (cbc:Percent) >= 0 if ``or_zero``: the untyped values are compared as xs:double. """
        return any(
            (sign := _compare_with_zero(percent)) > 0 or (or_zero and sign == 0)
            for percent in ev.nodes('cbc:Percent', tax_category)
        )

    # -------------------------------------------------------------------------
    # Rules
    # -------------------------------------------------------------------------

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AE-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Reverse "
                "charge\" shall contain in the VAT Breakdown (BG-23) exactly one VAT category code (BT-118) equal "
                "with \"VAT reverse charge\".",
    )
    def BR_AE_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'AE')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AE-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category "
                "code (BT-151) is \"Reverse charge\" shall contain the Seller VAT Identifier (BT-31), the Seller Tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63) and the "
                "Buyer VAT identifier (BT-48) and/or the Buyer legal registration identifier (BT-47).",
    )
    def BR_AE_02(self, ev):
        return not self._uses_line_category(ev, 'AE') or self._has_reverse_charge_identifiers(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AE-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Reverse charge\" shall contain the Seller VAT Identifier "
                "(BT-31), the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT "
                "identifier (BT-63) and the Buyer VAT identifier (BT-48) and/or the Buyer legal registration "
                "identifier (BT-47).",
    )
    def BR_AE_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'AE', charge_indicator=False)
            or self._has_reverse_charge_identifiers(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AE-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Reverse charge\" shall contain the Seller VAT Identifier (BT-31), "
                "the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier "
                "(BT-63) and the Buyer VAT identifier (BT-48) and/or the Buyer legal registration identifier (BT-47).",
    )
    def BR_AE_04(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'AE', charge_indicator=True)
            or self._has_reverse_charge_identifiers(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-E-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Exempt from "
                "VAT\" shall contain exactly one VAT breakdown (BG-23) with the VAT category code (BT-118) equal to "
                "\"Exempt from VAT\".",
    )
    def BR_E_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'E')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-E-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category code "
                "(BT-151) is \"Exempt from VAT\" shall contain the Seller VAT Identifier (BT-31), the Seller tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_E_02(self, ev):
        return not self._uses_line_category(ev, 'E') or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-E-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Exempt from VAT\" shall contain the Seller VAT Identifier "
                "(BT-31), the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT "
                "identifier (BT-63).",
    )
    def BR_E_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'E', charge_indicator=False)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-E-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Exempt from VAT\" shall contain the Seller VAT Identifier (BT-31), "
                "the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier "
                "(BT-63).",
    )
    def BR_E_04(self, ev):
        return not self._uses_allowance_charge_category(ev, 'E', charge_indicator=True) or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-G-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Export "
                "outside the EU\" shall contain in the VAT breakdown (BG-23) exactly one VAT category code (BT-118) "
                "equal with \"Export outside the EU\".",
    )
    def BR_G_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'G')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-G-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category code "
                "(BT-151) is \"Export outside the EU\" shall contain the Seller VAT Identifier (BT-31) or the Seller "
                "tax representative VAT identifier (BT-63).",
    )
    def BR_G_02(self, ev):
        return not self._uses_line_category(ev, 'G') or self._has_seller_tax_identifier(ev, vat_scheme=True)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-G-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Export outside the EU\" shall contain the Seller VAT "
                "Identifier (BT-31) or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_G_03(self, ev):
        # The test checks the VAT scheme only in its second part: (A and <seller VAT identifier>) or not(B), where B
        # implies A.
        return (
            not self._uses_allowance_charge_category(ev, 'G', charge_indicator=False)
            or self._has_seller_tax_identifier(ev, vat_scheme=True)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-G-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Export outside the EU\" shall contain the Seller VAT Identifier "
                "(BT-31) or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_G_04(self, ev):
        # Same as BR-G-03.
        return (
            not self._uses_allowance_charge_category(ev, 'G', charge_indicator=True)
            or self._has_seller_tax_identifier(ev, vat_scheme=True)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is "
                "\"Intra-community supply\" shall contain in the VAT breakdown (BG-23) exactly one VAT category code "
                "(BT-118) equal with \"Intra-community supply\".",
    )
    def BR_IC_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'K')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category "
                "code (BT-151) is \"Intra-community supply\" shall contain the Seller VAT Identifier (BT-31) or the "
                "Seller tax representative VAT identifier (BT-63) and the Buyer VAT identifier (BT-48).",
    )
    def BR_IC_02(self, ev):
        return not self._uses_line_category(ev, 'K') or self._has_intra_community_identifiers(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Intra-community supply\" shall contain the Seller VAT "
                "Identifier (BT-31) or the Seller tax representative VAT identifier (BT-63) and the Buyer VAT "
                "identifier (BT-48).",
    )
    def BR_IC_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'K', charge_indicator=False)
            or self._has_intra_community_identifiers(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Intra-community supply\" shall contain the Seller VAT Identifier "
                "(BT-31) or the Seller tax representative VAT identifier (BT-63) and the Buyer VAT identifier (BT-48).",
    )
    def BR_IC_04(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'K', charge_indicator=True)
            or self._has_intra_community_identifiers(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-11]-In an Invoice with a VAT breakdown (BG-23) where the VAT category code (BT-118) is "
                "\"Intra-community supply\" the Actual delivery date (BT-72) or the Invoicing period (BG-14) shall "
                "not be blank.",
    )
    def BR_IC_11(self, ev):
        if not self._has_vat_breakdown_id(ev, 'K'):
            return True
        delivery_date = ev.only(ev.nodes('cac:Delivery/cbc:ActualDeliveryDate'))
        return len(ev.string_value(delivery_date)) > 1 or ev.node.find('cac:InvoicePeriod/*', NS) is not None

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-IC-12]-In an Invoice with a VAT breakdown (BG-23) where the VAT category code (BT-118) is "
                "\"Intra-community supply\" the Deliver to country code (BT-80) shall not be blank.",
    )
    def BR_IC_12(self, ev):
        if not self._has_vat_breakdown_id(ev, 'K'):
            return True
        country = ev.only(ev.nodes('cac:Delivery/cac:DeliveryLocation/cac:Address/cac:Country/cbc:IdentificationCode'))
        return len(ev.string_value(country)) > 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AF-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"IGIC\" "
                "shall contain in the VAT breakdown (BG-23) at least one VAT category code (BT-118) equal with "
                "\"IGIC\".",
    )
    def BR_AF_01(self, ev):
        # Unlike BR-AE-01 and others, at least one VAT breakdown, checked with [cbc:ID = 'L'] (without the VAT scheme)
        # when the category is used, else with [normalize-space(cbc:ID) = 'L'][VAT].
        if self._uses_category_in_allowance_charges_or_lines(ev, 'L'):
            return self._has_vat_breakdown_exact_id(ev, 'L', vat_scheme=False)
        return not self._has_vat_scheme(ev, self._categories(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', 'L'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AF-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category "
                "code (BT-151) is \"IGIC\" shall contain the Seller VAT Identifier (BT-31), the Seller tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_AF_02(self, ev):
        return not self._uses_line_category(ev, 'L') or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AF-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"IGIC\" shall contain the Seller VAT Identifier (BT-31), the "
                "Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier "
                "(BT-63).",
    )
    def BR_AF_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'L', charge_indicator=False)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AF-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"IGIC\" shall contain the Seller VAT Identifier (BT-31), the Seller "
                "Tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_AF_04(self, ev):
        # The test checks [normalize-space(cbc:ID)='L'] in its first part and [cbc:ID='L'] in the second one:
        # (A and <seller identifier>) or not(B), where B implies A.
        return (
            not self._uses_allowance_charge_category(ev, 'L', charge_indicator=True, exact_id=True)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AG-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"IPSI\" "
                "shall contain in the VAT breakdown (BG-23) at least one VAT category code (BT-118) equal with "
                "\"IPSI\".",
    )
    def BR_AG_01(self, ev):
        # Like BR-AF-01, but [cbc:ID = 'M'] is checked with the VAT scheme.
        if self._uses_category_in_allowance_charges_or_lines(ev, 'M'):
            return self._has_vat_breakdown_exact_id(ev, 'M', vat_scheme=True)
        return not self._has_vat_scheme(ev, self._categories(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', 'M'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AG-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category "
                "code (BT-151) is \"IPSI\" shall contain the Seller VAT Identifier (BT-31), the Seller tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_AG_02(self, ev):
        return not self._uses_line_category(ev, 'M') or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AG-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"IPSI\" shall contain the Seller VAT Identifier (BT-31), the "
                "Seller Tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier "
                "(BT-63).",
    )
    def BR_AG_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'M', charge_indicator=False)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-AG-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"IPSI\" shall contain the Seller VAT Identifier (BT-31), the Seller "
                "Tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_AG_04(self, ev):
        return not self._uses_allowance_charge_category(ev, 'M', charge_indicator=True) or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Not subject "
                "to VAT\" shall contain exactly one VAT breakdown group (BG-23) with the VAT category code (BT-118) "
                "equal to \"Not subject to VAT\".",
    )
    def BR_O_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'O')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category code "
                "(BT-151) is \"Not subject to VAT\" shall not contain the Seller VAT identifier (BT-31), the Seller "
                "tax representative VAT identifier (BT-63) or the Buyer VAT identifier (BT-48).",
    )
    def BR_O_02(self, ev):
        return not self._uses_line_category(ev, 'O') or self._has_no_vat_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Not subject to VAT\" shall not contain the Seller VAT "
                "identifier (BT-31), the Seller tax representative VAT identifier (BT-63) or the Buyer VAT identifier "
                "(BT-48).",
    )
    def BR_O_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'O', charge_indicator=False, document_level=True)
            or self._has_no_vat_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Not subject to VAT\" shall not contain the Seller VAT identifier "
                "(BT-31), the Seller tax representative VAT identifier (BT-63) or the Buyer VAT identifier (BT-48).",
    )
    def BR_O_04(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'O', charge_indicator=True, document_level=True)
            or self._has_no_vat_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-11]-An Invoice that contains a VAT breakdown group (BG-23) with a VAT category code (BT-118) "
                "\"Not subject to VAT\" shall not contain other VAT breakdown groups (BG-23).",
    )
    def BR_O_11(self, ev):
        # count(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) != 'O'][VAT]) = 0
        return not self._has_vat_breakdown_id(ev, 'O') or not self._has_other_vat_category(
            ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', 'O',
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-12]-An Invoice that contains a VAT breakdown group (BG-23) with a VAT category code (BT-118) "
                "\"Not subject to VAT\" shall not contain an Invoice line (BG-25) where the Invoiced item VAT "
                "category code (BT-151) is not \"Not subject to VAT\".",
    )
    def BR_O_12(self, ev):
        # count(//cac:ClassifiedTaxCategory[normalize-space(cbc:ID) != 'O'][VAT]) = 0
        return not self._has_vat_breakdown_id(ev, 'O') or not self._has_other_vat_category(
            ev, '//cac:ClassifiedTaxCategory', 'O',
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-13]-An Invoice that contains a VAT breakdown group (BG-23) with a VAT category code (BT-118) "
                "\"Not subject to VAT\" shall not contain Document level allowances (BG-20) where Document level "
                "allowance VAT category code (BT-95) is not \"Not subject to VAT\".",
    )
    def BR_O_13(self, ev):
        return not self._has_vat_breakdown_id(ev, 'O') or not self._uses_other_allowance_charge_category(
            ev, 'O', charge_indicator=False,
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-O-14]-An Invoice that contains a VAT breakdown group (BG-23) with a VAT category code (BT-118) "
                "\"Not subject to VAT\" shall not contain Document level charges (BG-21) where Document level charge "
                "VAT category code (BT-102) is not \"Not subject to VAT\".",
    )
    def BR_O_14(self, ev):
        return not self._has_vat_breakdown_id(ev, 'O') or not self._uses_other_allowance_charge_category(
            ev, 'O', charge_indicator=True,
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-S-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Standard "
                "rated\" shall contain in the VAT breakdown (BG-23) at least one VAT category code (BT-118) equal "
                "with \"Standard rated\".",
    )
    def BR_S_01(self, ev):
        # Unlike the other categories, the VAT scheme is not checked.
        is_used = (
            bool(self._categories(ev, '//cac:AllowanceCharge/cac:TaxCategory', 'S'))
            or bool(self._categories(ev, '//cac:ClassifiedTaxCategory', 'S'))
        )
        return is_used == bool(self._categories(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory', 'S'))

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-S-02]-An Invoice that contains an Invoice line (BG-25) where the Invoiced item VAT category code "
                "(BT-151) is \"Standard rated\" shall contain the Seller VAT Identifier (BT-31), the Seller tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_S_02(self, ev):
        # The VAT scheme is not checked in the second part of the test: a line of category S in another scheme fails.
        return not self._categories(ev, '//cac:ClassifiedTaxCategory', 'S') or (
            self._uses_line_category(ev, 'S') and self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-S-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Standard rated\" shall contain the Seller VAT Identifier "
                "(BT-31), the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT "
                "identifier (BT-63).",
    )
    def BR_S_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'S', charge_indicator=False)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-S-04]-An Invoice that contains a Document level charge (BG-21) where the Document level charge "
                "VAT category code (BT-102) is \"Standard rated\" shall contain the Seller VAT Identifier (BT-31), "
                "the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier "
                "(BT-63).",
    )
    def BR_S_04(self, ev):
        return not self._uses_allowance_charge_category(ev, 'S', charge_indicator=True) or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-Z-01]-An Invoice that contains an Invoice line (BG-25), a Document level allowance (BG-20) or a "
                "Document level charge (BG-21) where the VAT category code (BT-151, BT-95 or BT-102) is \"Zero "
                "rated\" shall contain in the VAT breakdown (BG-23) exactly one VAT category code (BT-118) equal with "
                "\"Zero rated\".",
    )
    def BR_Z_01(self, ev):
        return self._check_unique_vat_breakdown(ev, 'Z')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-Z-02]-An Invoice that contains an Invoice line where the Invoiced item VAT category code "
                "(BT-151) is \"Zero rated\" shall contain the Seller VAT Identifier (BT-31), the Seller tax "
                "registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_Z_02(self, ev):
        return not self._uses_line_category(ev, 'Z') or self._has_seller_tax_identifier(ev)

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-Z-03]-An Invoice that contains a Document level allowance (BG-20) where the Document level "
                "allowance VAT category code (BT-95) is \"Zero rated\" shall contain the Seller VAT Identifier "
                "(BT-31), the Seller tax registration identifier (BT-32) and/or the Seller tax representative VAT "
                "identifier (BT-63).",
    )
    def BR_Z_03(self, ev):
        return (
            not self._uses_allowance_charge_category(ev, 'Z', charge_indicator=False)
            or self._has_seller_tax_identifier(ev)
        )

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_MODEL,
        message="[BR-Z-04]-An Invoice that contains a Document level charge where the Document level charge VAT "
                "category code (BT-102) is \"Zero rated\" shall contain the Seller VAT Identifier (BT-31), the Seller "
                "tax registration identifier (BT-32) and/or the Seller tax representative VAT identifier (BT-63).",
    )
    def BR_Z_04(self, ev):
        return not self._uses_allowance_charge_category(ev, 'Z', charge_indicator=True) or self._has_seller_tax_identifier(ev)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-08]-In a VAT breakdown (BG-23) where the VAT category code (BT-118) is \"Reverse charge\" the "
                "VAT category taxable amount (BT-116) shall equal the sum of Invoice line net amounts (BT-131) minus "
                "the sum of Document level allowance amounts (BT-92) plus the sum of Document level charge amounts "
                "(BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Reverse charge\".",
    )
    def BR_AE_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'AE')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where the VAT category "
                "code (BT-118) is \"Reverse charge\" shall be 0 (zero).",
    )
    def BR_AE_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"Reverse charge\" shall have a "
                "VAT exemption reason code (BT-121), meaning \"Reverse charge\" or the VAT exemption reason text "
                "(BT-120) \"Reverse charge\" (or the equivalent standard text in another language).",
    )
    def BR_AE_10(self, ev):
        return self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category "
                "code (BT-95) is \"Reverse charge\" the Document level allowance VAT rate (BT-96) shall be 0 (zero).",
    )
    def BR_AE_06(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Reverse charge\" the Document level charge VAT rate (BT-103) shall be 0 (zero).",
    )
    def BR_AE_07(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'AE'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AE-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is "
                "\"Reverse charge\" the Invoiced item VAT rate (BT-152) shall be 0 (zero).",
    )
    def BR_AE_05(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-08]-In a VAT breakdown (BG-23) where the VAT category code (BT-118) is \"Exempt from VAT\" the "
                "VAT category taxable amount (BT-116) shall equal the sum of Invoice line net amounts (BT-131) minus "
                "the sum of Document level allowance amounts (BT-92) plus the sum of Document level charge amounts "
                "(BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Exempt from VAT\".",
    )
    def BR_E_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'E')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-09]-The VAT category tax amount (BT-117) In a VAT breakdown (BG-23) where the VAT category "
                "code (BT-118) equals \"Exempt from VAT\" shall equal 0 (zero).",
    )
    def BR_E_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"Exempt from VAT\" shall have a "
                "VAT exemption reason code (BT-121) or a VAT exemption reason text (BT-120).",
    )
    def BR_E_10(self, ev):
        return self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category code "
                "(BT-95) is \"Exempt from VAT\", the Document level allowance VAT rate (BT-96) shall be 0 (zero).",
    )
    def BR_E_06(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Exempt from VAT\", the Document level charge VAT rate (BT-103) shall be 0 (zero).",
    )
    def BR_E_07(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'E'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-E-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is \"Exempt "
                "from VAT\", the Invoiced item VAT rate (BT-152) shall be 0 (zero).",
    )
    def BR_E_05(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-08]-In a VAT breakdown (BG-23) where the VAT category code (BT-118) is \"Export outside the "
                "EU\" the VAT category taxable amount (BT-116) shall equal the sum of Invoice line net amounts "
                "(BT-131) minus the sum of Document level allowance amounts (BT-92) plus the sum of Document level "
                "charge amounts (BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Export outside the "
                "EU\".",
    )
    def BR_G_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'G')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where the VAT category "
                "code (BT-118) is \"Export outside the EU\" shall be 0 (zero).",
    )
    def BR_G_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-10]-A VAT breakdown (BG-23) with the VAT Category code (BT-118) \"Export outside the EU\" "
                "shall have a VAT exemption reason code (BT-121), meaning \"Export outside the EU\" or the VAT "
                "exemption reason text (BT-120) \"Export outside the EU\" (or the equivalent standard text in another "
                "language).",
    )
    def BR_G_10(self, ev):
        return self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category code "
                "(BT-95) is \"Export outside the EU\" the Document level allowance VAT rate (BT-96) shall be 0 (zero).",
    )
    def BR_G_06(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Export outside the EU\" the Document level charge VAT rate (BT-103) shall be 0 (zero).",
    )
    def BR_G_07(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'G'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-G-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is \"Export "
                "outside the EU\" the Invoiced item VAT rate (BT-152) shall be 0 (zero).",
    )
    def BR_G_05(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-08]-In a VAT breakdown (BG-23) where the VAT category code (BT-118) is \"Intra-community "
                "supply\" the VAT category taxable amount (BT-116) shall equal the sum of Invoice line net amounts "
                "(BT-131) minus the sum of Document level allowance amounts (BT-92) plus the sum of Document level "
                "charge amounts (BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Intra-community "
                "supply\".",
    )
    def BR_IC_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'K')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where the VAT category "
                "code (BT-118) is \"Intra-community supply\" shall be 0 (zero).",
    )
    def BR_IC_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-10]-A VAT breakdown (BG-23) with the VAT Category code (BT-118) \"Intra-community supply\" "
                "shall have a VAT exemption reason code (BT-121), meaning \"Intra-community supply\" or the VAT "
                "exemption reason text (BT-120) \"Intra-community supply\" (or the equivalent standard text in "
                "another language).",
    )
    def BR_IC_10(self, ev):
        return self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category "
                "code (BT-95) is \"Intra-community supply\" the Document level allowance VAT rate (BT-96) shall be 0 "
                "(zero).",
    )
    def BR_IC_06(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Intra-community supply\" the Document level charge VAT rate (BT-103) shall be 0 (zero).",
    )
    def BR_IC_07(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'K'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-IC-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is "
                "\"Intracommunity supply\" the Invoiced item VAT rate (BT-152) shall be 0 (zero).",
    )
    def BR_IC_05(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-08]-For each different value of VAT category rate (BT-119) where the VAT category code "
                "(BT-118) is \"IGIC\", the VAT category taxable amount (BT-116) in a VAT breakdown (BG-23) shall "
                "equal the sum of Invoice line net amounts (BT-131) plus the sum of document level charge amounts "
                "(BT-99) minus the sum of document level allowance amounts (BT-92) where the VAT category code "
                "(BT-151, BT-102, BT-95) is \"IGIC\" and the VAT rate (BT-152, BT-103, BT-96) equals the VAT category "
                "rate (BT-119).",
    )
    def BR_AF_08(self, ev):
        return self._check_vat_breakdown_taxable_amount_per_rate(ev, ev.node, 'L')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where VAT category code "
                "(BT-118) is \"IGIC\" shall equal the VAT category taxable amount (BT-116) multiplied by the VAT "
                "category rate (BT-119).",
    )
    def BR_AF_09(self, ev):
        return self._check_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"IGIC\" shall not have a VAT "
                "exemption reason code (BT-121) or VAT exemption reason text (BT-120).",
    )
    def BR_AF_10(self, ev):
        return not self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category "
                "code (BT-95) is \"IGIC\" the Document level allowance VAT rate (BT-96) shall be 0 (zero) or greater "
                "than zero.",
    )
    def BR_AF_06(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"IGIC\" the Document level charge VAT rate (BT-103) shall be 0 (zero) or greater than "
                "zero.",
    )
    def BR_AF_07(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'L'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AF-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is \"IGIC\" "
                "the invoiced item VAT rate (BT-152) shall be 0 (zero) or greater than zero.",
    )
    def BR_AF_05(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-08]-For each different value of VAT category rate (BT-119) where the VAT category code "
                "(BT-118) is \"IPSI\", the VAT category taxable amount (BT-116) in a VAT breakdown (BG-23) shall "
                "equal the sum of Invoice line net amounts (BT-131) plus the sum of document level charge amounts "
                "(BT-99) minus the sum of document level allowance amounts (BT-92) where the VAT category code "
                "(BT-151, BT-102, BT-95) is \"IPSI\" and the VAT rate (BT-152, BT-103, BT-96) equals the VAT category "
                "rate (BT-119).",
    )
    def BR_AG_08(self, ev):
        return self._check_vat_breakdown_taxable_amount_per_rate(ev, ev.node, 'M')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where VAT category code "
                "(BT-118) is \"IPSI\" shall equal the VAT category taxable amount (BT-116) multiplied by the VAT "
                "category rate (BT-119).",
    )
    def BR_AG_09(self, ev):
        return self._check_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"IPSI\" shall not have a VAT "
                "exemption reason code (BT-121) or VAT exemption reason text (BT-120).",
    )
    def BR_AG_10(self, ev):
        return not self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category "
                "code (BT-95) is \"IPSI\" the Document level allowance VAT rate (BT-96) shall be 0 (zero) or greater "
                "than zero.",
    )
    def BR_AG_06(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"IPSI\" the Document level charge VAT rate (BT-103) shall be 0 (zero) or greater than "
                "zero.",
    )
    def BR_AG_07(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'M'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-AG-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is \"IPSI\" "
                "the Invoiced item VAT rate (BT-152) shall be 0 (zero) or greater than zero.",
    )
    def BR_AG_05(self, ev):
        return self._has_positive_vat_rate(ev, ev.node, or_zero=True)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-08]-In a VAT breakdown (BG-23) where the VAT category code (BT-118) is \" Not subject to VAT\" "
                "the VAT category taxable amount (BT-116) shall equal the sum of Invoice line net amounts (BT-131) "
                "minus the sum of Document level allowance amounts (BT-92) plus the sum of Document level charge "
                "amounts (BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Not subject to VAT\".",
    )
    def BR_O_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'O')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where the VAT category "
                "code (BT-118) is \"Not subject to VAT\" shall be 0 (zero).",
    )
    def BR_O_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \" Not subject to VAT\" shall have "
                "a VAT exemption reason code (BT-121), meaning \" Not subject to VAT\" or a VAT exemption reason text "
                "(BT-120) \" Not subject to VAT\" (or the equivalent standard text in another language).",
    )
    def BR_O_10(self, ev):
        return self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-06]-A Document level allowance (BG-20) where VAT category code (BT-95) is \"Not subject to "
                "VAT\" shall not contain a Document level allowance VAT rate (BT-96).",
    )
    def BR_O_06(self, ev):
        return not ev.nodes('cbc:Percent')

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-07]-A Document level charge (BG-21) where the VAT category code (BT-102) is \"Not subject to "
                "VAT\" shall not contain a Document level charge VAT rate (BT-103).",
    )
    def BR_O_07(self, ev):
        return not ev.nodes('cbc:Percent')

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'O'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-O-05]-An Invoice line (BG-25) where the VAT category code (BT-151) is \"Not subject to VAT\" "
                "shall not contain an Invoiced item VAT rate (BT-152).",
    )
    def BR_O_05(self, ev):
        return not ev.nodes('cbc:Percent')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-08]-For each different value of VAT category rate (BT-119) where the VAT category code "
                "(BT-118) is \"Standard rated\", the VAT category taxable amount (BT-116) in a VAT breakdown (BG-23) "
                "shall equal the sum of Invoice line net amounts (BT-131) plus the sum of document level charge "
                "amounts (BT-99) minus the sum of document level allowance amounts (BT-92) where the VAT category "
                "code (BT-151, BT-102, BT-95) is \"Standard rated\" and the VAT rate (BT-152, BT-103, BT-96) equals "
                "the VAT category rate (BT-119).",
    )
    def BR_S_08(self, ev):
        return self._check_vat_breakdown_taxable_amount_per_rate(ev, ev.node, 'S', category_used=True)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where VAT category code "
                "(BT-118) is \"Standard rated\" shall equal the VAT category taxable amount (BT-116) multiplied by "
                "the VAT category rate (BT-119).",
    )
    def BR_S_09(self, ev):
        return self._check_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"Standard rate\" shall not have a "
                "VAT exemption reason code (BT-121) or VAT exemption reason text (BT-120).",
    )
    def BR_S_10(self, ev):
        return not self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category code "
                "(BT-95) is \"Standard rated\" the Document level allowance VAT rate (BT-96) shall be greater than "
                "zero.",
    )
    def BR_S_06(self, ev):
        return self._has_positive_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Standard rated\" the Document level charge VAT rate (BT-103) shall be greater than "
                "zero.",
    )
    def BR_S_07(self, ev):
        return self._has_positive_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'S'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-S-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is "
                "\"Standard rated\" the Invoiced item VAT rate (BT-152) shall be greater than zero.",
    )
    def BR_S_05(self, ev):
        return self._has_positive_vat_rate(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-08]-In a VAT breakdown (BG-23) where VAT category code (BT-118) is \"Zero rated\" the VAT "
                "category taxable amount (BT-116) shall equal the sum of Invoice line net amount (BT-131) minus the "
                "sum of Document level allowance amounts (BT-92) plus the sum of Document level charge amounts "
                "(BT-99) where the VAT category codes (BT-151, BT-95, BT-102) are \"Zero rated\".",
    )
    def BR_Z_08(self, ev):
        return self._check_vat_breakdown_taxable_amount(ev, ev.node, 'Z')

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-09]-The VAT category tax amount (BT-117) in a VAT breakdown (BG-23) where VAT category code "
                "(BT-118) is \"Zero rated\" shall equal 0 (zero).",
    )
    def BR_Z_09(self, ev):
        return self._has_zero_vat_breakdown_tax_amount(ev, ev.node)

    @context(
        "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-10]-A VAT breakdown (BG-23) with VAT Category code (BT-118) \"Zero rated\" shall not have a "
                "VAT exemption reason code (BT-121) or VAT exemption reason text (BT-120).",
    )
    def BR_Z_10(self, ev):
        return not self._has_tax_exemption_reason(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cac:TaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-06]-In a Document level allowance (BG-20) where the Document level allowance VAT category code "
                "(BT-95) is \"Zero rated\" the Document level allowance VAT rate (BT-96) shall be 0 (zero).",
    )
    def BR_Z_06(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cac:TaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-07]-In a Document level charge (BG-21) where the Document level charge VAT category code "
                "(BT-102) is \"Zero rated\" the Document level charge VAT rate (BT-103) shall be 0 (zero).",
    )
    def BR_Z_07(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    @context(
        "cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]"
        " | cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory[normalize-space(cbc:ID) = 'Z'][cac:TaxScheme"
        "[normalize-space(translate(cbc:ID, 'vat', 'VAT')) = 'VAT']]",
        pattern=UBL_MODEL,
        message="[BR-Z-05]-In an Invoice line (BG-25) where the Invoiced item VAT category code (BT-151) is \"Zero "
                "rated\" the Invoiced item VAT rate (BT-152) shall be 0 (zero).",
    )
    def BR_Z_05(self, ev):
        return self._has_zero_vat_rate(ev, ev.node)

    # -----------------------------------------------------------------------------------------------------------------
    # Pattern UBL-syntax: UBL-CR-* (elements not used by EN 16931), UBL-SR-* (cardinalities), UBL-DT-* (data types).
    # -----------------------------------------------------------------------------------------------------------------

    def _exists(self, ev, path):
        """ boolean(<path>), <path> being relative to the root or starting with '//'.

        Most of the paths checked by the UBL-CR rules name elements absent from the document, which the tree cache
        tells immediately: the XPath expression is only evaluated when the last step is present.
        """
        last_step = _LAST_STEPS.get(path)
        if last_step is None:
            name = path.rpartition('/')[2]
            if name[0] == '@':
                last_step = _LAST_STEPS[path] = (True, name[1:])
            else:
                prefix, _sep, local_name = name.partition(':')
                last_step = _LAST_STEPS[path] = (False, f'{{{NS[prefix]}}}{local_name}')
        is_attribute, name = last_step
        if not (ev.present_attribute(name) if is_attribute else ev.present(name)):
            return False
        return ev.xpath(ev.root, f'boolean({path})')

    @context(
        '//cac:PostalAddress | //cac:Address',
        pattern=UBL_SYNTAX, message='[UBL-SR-51]-An address can only have one third line.',
    )
    def UBL_SR_51(self, ev):
        return ev.xpath(ev.node, 'not(cac:AddressLine) or count(cac:AddressLine) = 1')

    @context(
        'cac:AccountingSupplierParty/cac:Party',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-42]-Party tax scheme shall occur maximum twice in accounting supplier party',
    )
    def UBL_SR_42(self, ev):
        # (count(cac:PartyTaxScheme) <= 2)
        return len(ev.nodes('cac:PartyTaxScheme')) <= 2

    @context(
        'cac:AdditionalDocumentReference',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-33]-Supporting document description shall occur maximum once',
    )
    def UBL_SR_33(self, ev):
        # (count(cbc:DocumentDescription) <= 1)
        return len(ev.nodes('cbc:DocumentDescription')) <= 1

    @context(
        'cac:AdditionalDocumentReference',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-43]-Scheme identifier shall only be used for invoiced object (document type code with value 130 or 50)',
    )
    def UBL_SR_43(self, ev):
        return ev.xpath(ev.node, "((cbc:DocumentTypeCode='130') or ((local-name(/*) = 'CreditNote') and (cbc:DocumentTypeCode='50')) or (not(cbc:ID/@schemeID) and not(cbc:DocumentTypeCode)))")

    @context(
        "//*[substring(name(), string-length(name()) - 5) = 'Amount'"
        " and not(substring(name(), string-length(name()) - 10) = 'PriceAmount')"
        ' and not(ancestor::cac:Price/cac:AllowanceCharge)]',
        pattern=UBL_SYNTAX, message='[UBL-DT-01]-Amounts shall be decimal up to two fraction digits',
    )
    def UBL_DT_01(self, ev):
        # string-length(substring-after(.,'.'))<=2
        return len(ev.string_value(ev.node).partition('.')[2]) <= 2

    @context(
        "//*[substring(name(), string-length(name()) - 11) = 'BinaryObject']",
        pattern=UBL_SYNTAX,
        message='[UBL-DT-06]-Binary object elements shall contain the mime code attribute',
    )
    def UBL_DT_06(self, ev):
        # (@mimeCode)
        return bool(ev.nodes('@mimeCode'))

    @context(
        "//*[substring(name(), string-length(name()) - 11) = 'BinaryObject']",
        pattern=UBL_SYNTAX,
        message='[UBL-DT-07]-Binary object elements shall contain the file name attribute',
    )
    def UBL_DT_07(self, ev):
        # (@filename)
        return bool(ev.nodes('@filename'))

    @context('cac:Delivery', pattern=UBL_SYNTAX, message='[UBL-SR-25]-Deliver to party name shall occur maximum once')
    def UBL_SR_25(self, ev):
        # (count(cac:DeliveryParty/cac:PartyName/cbc:Name) <= 1)
        return len(ev.nodes('cac:DeliveryParty/cac:PartyName/cbc:Name')) <= 1

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false' or normalize-space(.) = '0']]",
        pattern=UBL_SYNTAX,
        message='[UBL-SR-30]-Document level allowance reason shall occur maximum once',
    )
    def UBL_SR_30(self, ev):
        # (count(cbc:AllowanceChargeReason) <= 1)
        return len(ev.nodes('cbc:AllowanceChargeReason')) <= 1

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true' or normalize-space(.) = '1']]",
        pattern=UBL_SYNTAX, message='[UBL-SR-31]-Document level charge reason shall occur maximum once',
    )
    def UBL_SR_31(self, ev):
        # (count(cbc:AllowanceChargeReason) <= 1)
        return len(ev.nodes('cbc:AllowanceChargeReason')) <= 1

    @context(
        'cac:PartyTaxScheme',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-53]- CompanyID (VAT Identifier) must be stated when providing the PartyTaxScheme/TaxScheme/ID.',
    )
    def UBL_SR_53(self, ev):
        return ev.xpath(ev.node, 'boolean(cac:TaxScheme/cbc:ID) and boolean(cbc:CompanyID)')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-CR-001]-A UBL invoice should not include extensions',
    )
    def UBL_CR_001(self, ev):
        # not(ext:UBLExtensions)
        return not self._exists(ev, 'ext:UBLExtensions')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-002]-A UBL invoice should not include the UBLVersionID or it should be 2.1',
    )
    def UBL_CR_002(self, ev):
        return ev.xpath(ev.node, "not(cbc:UBLVersionID) or cbc:UBLVersionID = '2.1'")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-003]-A UBL invoice should not include the ProfileExecutionID',
    )
    def UBL_CR_003(self, ev):
        # not(cbc:ProfileExecutionID)
        return not self._exists(ev, 'cbc:ProfileExecutionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-004]-A UBL invoice should not include the CopyIndicator',
    )
    def UBL_CR_004(self, ev):
        # not(cbc:CopyIndicator)
        return not self._exists(ev, 'cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-CR-005]-A UBL invoice should not include the UUID',
    )
    def UBL_CR_005(self, ev):
        # not(cbc:UUID)
        return not self._exists(ev, 'cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-006]-A UBL invoice should not include the IssueTime',
    )
    def UBL_CR_006(self, ev):
        # not(cbc:IssueTime)
        return not self._exists(ev, 'cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-007]-A UBL invoice should not include the PricingCurrencyCode',
    )
    def UBL_CR_007(self, ev):
        # not(cbc:PricingCurrencyCode)
        return not self._exists(ev, 'cbc:PricingCurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-008]-A UBL invoice should not include the PaymentCurrencyCode',
    )
    def UBL_CR_008(self, ev):
        # not(cbc:PaymentCurrencyCode)
        return not self._exists(ev, 'cbc:PaymentCurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-009]-A UBL invoice should not include the PaymentAlternativeCurrencyCode',
    )
    def UBL_CR_009(self, ev):
        # not(cbc:PaymentAlternativeCurrencyCode)
        return not self._exists(ev, 'cbc:PaymentAlternativeCurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-010]-A UBL invoice should not include the AccountingCostCode',
    )
    def UBL_CR_010(self, ev):
        # not(cbc:AccountingCostCode)
        return not self._exists(ev, 'cbc:AccountingCostCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-011]-A UBL invoice should not include the LineCountNumeric',
    )
    def UBL_CR_011(self, ev):
        # not(cbc:LineCountNumeric)
        return not self._exists(ev, 'cbc:LineCountNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-012]-A UBL invoice should not include the InvoicePeriod StartTime',
    )
    def UBL_CR_012(self, ev):
        # not(cac:InvoicePeriod/cbc:StartTime)
        return not self._exists(ev, 'cac:InvoicePeriod/cbc:StartTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-013]-A UBL invoice should not include the InvoicePeriod EndTime',
    )
    def UBL_CR_013(self, ev):
        # not(cac:InvoicePeriod/cbc:EndTime)
        return not self._exists(ev, 'cac:InvoicePeriod/cbc:EndTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-014]-A UBL invoice should not include the InvoicePeriod DurationMeasure',
    )
    def UBL_CR_014(self, ev):
        # not(cac:InvoicePeriod/cbc:DurationMeasure)
        return not self._exists(ev, 'cac:InvoicePeriod/cbc:DurationMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-015]-A UBL invoice should not include the InvoicePeriod Description',
    )
    def UBL_CR_015(self, ev):
        # not(cac:InvoicePeriod/cbc:Description)
        return not self._exists(ev, 'cac:InvoicePeriod/cbc:Description')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-016]-A UBL invoice should not include the OrderReference CopyIndicator',
    )
    def UBL_CR_016(self, ev):
        # not(cac:OrderReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:OrderReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-017]-A UBL invoice should not include the OrderReference UUID',
    )
    def UBL_CR_017(self, ev):
        # not(cac:OrderReference/cbc:UUID)
        return not self._exists(ev, 'cac:OrderReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-018]-A UBL invoice should not include the OrderReference IssueDate',
    )
    def UBL_CR_018(self, ev):
        # not(cac:OrderReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:OrderReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-019]-A UBL invoice should not include the OrderReference IssueTime',
    )
    def UBL_CR_019(self, ev):
        # not(cac:OrderReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:OrderReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-020]-A UBL invoice should not include the OrderReference CustomerReference',
    )
    def UBL_CR_020(self, ev):
        # not(cac:OrderReference/cbc:CustomerReference)
        return not self._exists(ev, 'cac:OrderReference/cbc:CustomerReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-021]-A UBL invoice should not include the OrderReference OrderTypeCode',
    )
    def UBL_CR_021(self, ev):
        # not(cac:OrderReference/cbc:OrderTypeCode)
        return not self._exists(ev, 'cac:OrderReference/cbc:OrderTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-022]-A UBL invoice should not include the OrderReference DocumentReference',
    )
    def UBL_CR_022(self, ev):
        # not(cac:OrderReference/cac:DocumentReference)
        return not self._exists(ev, 'cac:OrderReference/cac:DocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-023]-A UBL invoice should not include the BillingReference CopyIndicator',
    )
    def UBL_CR_023(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-024]-A UBL invoice should not include the BillingReference UUID',
    )
    def UBL_CR_024(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-025]-A UBL invoice should not include the BillingReference IssueTime',
    )
    def UBL_CR_025(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-026]-A UBL invoice should not include the BillingReference DocumentTypeCode',
    )
    def UBL_CR_026(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentTypeCode)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-027]-A UBL invoice should not include the BillingReference DocumentType',
    )
    def UBL_CR_027(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-028]-A UBL invoice should not include the BillingReference Xpath',
    )
    def UBL_CR_028(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-029]-A UBL invoice should not include the BillingReference LanguageID',
    )
    def UBL_CR_029(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-030]-A UBL invoice should not include the BillingReference LocaleCode',
    )
    def UBL_CR_030(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-031]-A UBL invoice should not include the BillingReference VersionID',
    )
    def UBL_CR_031(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-032]-A UBL invoice should not include the BillingReference DocumentStatusCode',
    )
    def UBL_CR_032(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-033]-A UBL invoice should not include the BillingReference DocumenDescription',
    )
    def UBL_CR_033(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-034]-A UBL invoice should not include the BillingReference Attachment',
    )
    def UBL_CR_034(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-035]-A UBL invoice should not include the BillingReference ValidityPeriod',
    )
    def UBL_CR_035(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-036]-A UBL invoice should not include the BillingReference IssuerParty',
    )
    def UBL_CR_036(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-037]-A UBL invoice should not include the BillingReference ResultOfVerification',
    )
    def UBL_CR_037(self, ev):
        # not(cac:BillingReference/cac:InvoiceDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:BillingReference/cac:InvoiceDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-038]-A UBL invoice should not include the BillingReference SelfBilledInvoiceDocumentReference',
    )
    def UBL_CR_038(self, ev):
        # not(cac:BillingReference/cac:SelfBilledInvoiceDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:SelfBilledInvoiceDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-039]-A UBL invoice should not include the BillingReference CreditNoteDocumentReference',
    )
    def UBL_CR_039(self, ev):
        # not(cac:BillingReference/cac:CreditNoteDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:CreditNoteDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-040]-A UBL invoice should not include the BillingReference SelfBilledCreditNoteDocumentReference',
    )
    def UBL_CR_040(self, ev):
        # not(cac:BillingReference/cac:SelfBilledCreditNoteDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:SelfBilledCreditNoteDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-041]-A UBL invoice should not include the BillingReference DebitNoteDocumentReference',
    )
    def UBL_CR_041(self, ev):
        # not(cac:BillingReference/cac:DebitNoteDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:DebitNoteDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-042]-A UBL invoice should not include the BillingReference ReminderDocumentReference',
    )
    def UBL_CR_042(self, ev):
        # not(cac:BillingReference/cac:ReminderDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:ReminderDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-043]-A UBL invoice should not include the BillingReference AdditionalDocumentReference',
    )
    def UBL_CR_043(self, ev):
        # not(cac:BillingReference/cac:AdditionalDocumentReference)
        return not self._exists(ev, 'cac:BillingReference/cac:AdditionalDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-044]-A UBL invoice should not include the BillingReference BillingReferenceLine',
    )
    def UBL_CR_044(self, ev):
        # not(cac:BillingReference/cac:BillingReferenceLine)
        return not self._exists(ev, 'cac:BillingReference/cac:BillingReferenceLine')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-045]-A UBL invoice should not include the DespatchDocumentReference CopyIndicator',
    )
    def UBL_CR_045(self, ev):
        # not(cac:DespatchDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-046]-A UBL invoice should not include the DespatchDocumentReference UUID',
    )
    def UBL_CR_046(self, ev):
        # not(cac:DespatchDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-047]-A UBL invoice should not include the DespatchDocumentReference IssueDate',
    )
    def UBL_CR_047(self, ev):
        # not(cac:DespatchDocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-048]-A UBL invoice should not include the DespatchDocumentReference IssueTime',
    )
    def UBL_CR_048(self, ev):
        # not(cac:DespatchDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-049]-A UBL invoice should not include the DespatchDocumentReference DocumentTypeCode',
    )
    def UBL_CR_049(self, ev):
        # not(cac:DespatchDocumentReference/cbc:DocumentTypeCode)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:DocumentTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-050]-A UBL invoice should not include the DespatchDocumentReference DocumentType',
    )
    def UBL_CR_050(self, ev):
        # not(cac:DespatchDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-051]-A UBL invoice should not include the DespatchDocumentReference Xpath',
    )
    def UBL_CR_051(self, ev):
        # not(cac:DespatchDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-052]-A UBL invoice should not include the DespatchDocumentReference LanguageID',
    )
    def UBL_CR_052(self, ev):
        # not(cac:DespatchDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-053]-A UBL invoice should not include the DespatchDocumentReference LocaleCode',
    )
    def UBL_CR_053(self, ev):
        # not(cac:DespatchDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-054]-A UBL invoice should not include the DespatchDocumentReference VersionID',
    )
    def UBL_CR_054(self, ev):
        # not(cac:DespatchDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-055]-A UBL invoice should not include the DespatchDocumentReference DocumentStatusCode',
    )
    def UBL_CR_055(self, ev):
        # not(cac:DespatchDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-056]-A UBL invoice should not include the DespatchDocumentReference DocumentDescription',
    )
    def UBL_CR_056(self, ev):
        # not(cac:DespatchDocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-057]-A UBL invoice should not include the DespatchDocumentReference Attachment',
    )
    def UBL_CR_057(self, ev):
        # not(cac:DespatchDocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-058]-A UBL invoice should not include the DespatchDocumentReference ValidityPeriod',
    )
    def UBL_CR_058(self, ev):
        # not(cac:DespatchDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-059]-A UBL invoice should not include the DespatchDocumentReference IssuerParty',
    )
    def UBL_CR_059(self, ev):
        # not(cac:DespatchDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-060]-A UBL invoice should not include the DespatchDocumentReference ResultOfVerification',
    )
    def UBL_CR_060(self, ev):
        # not(cac:DespatchDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:DespatchDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-061]-A UBL invoice should not include the ReceiptDocumentReference CopyIndicator',
    )
    def UBL_CR_061(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-062]-A UBL invoice should not include the ReceiptDocumentReference UUID',
    )
    def UBL_CR_062(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-063]-A UBL invoice should not include the ReceiptDocumentReference IssueDate',
    )
    def UBL_CR_063(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-064]-A UBL invoice should not include the ReceiptDocumentReference IssueTime',
    )
    def UBL_CR_064(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-065]-A UBL invoice should not include the ReceiptDocumentReference DocumentTypeCode',
    )
    def UBL_CR_065(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:DocumentTypeCode)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:DocumentTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-066]-A UBL invoice should not include the ReceiptDocumentReference DocumentType',
    )
    def UBL_CR_066(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-067]-A UBL invoice should not include the ReceiptDocumentReference Xpath',
    )
    def UBL_CR_067(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-068]-A UBL invoice should not include the ReceiptDocumentReference LanguageID',
    )
    def UBL_CR_068(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-069]-A UBL invoice should not include the ReceiptDocumentReference LocaleCode',
    )
    def UBL_CR_069(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-070]-A UBL invoice should not include the ReceiptDocumentReference VersionID',
    )
    def UBL_CR_070(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-071]-A UBL invoice should not include the ReceiptDocumentReference DocumentStatusCode',
    )
    def UBL_CR_071(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-072]-A UBL invoice should not include the ReceiptDocumentReference DocumentDescription',
    )
    def UBL_CR_072(self, ev):
        # not(cac:ReceiptDocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-073]-A UBL invoice should not include the ReceiptDocumentReference Attachment',
    )
    def UBL_CR_073(self, ev):
        # not(cac:ReceiptDocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-074]-A UBL invoice should not include the ReceiptDocumentReference ValidityPeriod',
    )
    def UBL_CR_074(self, ev):
        # not(cac:ReceiptDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-075]-A UBL invoice should not include the ReceiptDocumentReference IssuerParty',
    )
    def UBL_CR_075(self, ev):
        # not(cac:ReceiptDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-076]-A UBL invoice should not include the ReceiptDocumentReference ResultOfVerification',
    )
    def UBL_CR_076(self, ev):
        # not(cac:ReceiptDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:ReceiptDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-077]-A UBL invoice should not include the StatementDocumentReference',
    )
    def UBL_CR_077(self, ev):
        # not(cac:StatementDocumentReference)
        return not self._exists(ev, 'cac:StatementDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-078]-A UBL invoice should not include the OriginatorDocumentReference CopyIndicator',
    )
    def UBL_CR_078(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-079]-A UBL invoice should not include the OriginatorDocumentReference UUID',
    )
    def UBL_CR_079(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-080]-A UBL invoice should not include the OriginatorDocumentReference IssueDate',
    )
    def UBL_CR_080(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-081]-A UBL invoice should not include the OriginatorDocumentReference IssueTime',
    )
    def UBL_CR_081(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-082]-A UBL invoice should not include the OriginatorDocumentReference DocumentTypeCode',
    )
    def UBL_CR_082(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:DocumentTypeCode)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:DocumentTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-083]-A UBL invoice should not include the OriginatorDocumentReference DocumentType',
    )
    def UBL_CR_083(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-084]-A UBL invoice should not include the OriginatorDocumentReference Xpath',
    )
    def UBL_CR_084(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-085]-A UBL invoice should not include the OriginatorDocumentReference LanguageID',
    )
    def UBL_CR_085(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-086]-A UBL invoice should not include the OriginatorDocumentReference LocaleCode',
    )
    def UBL_CR_086(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-087]-A UBL invoice should not include the OriginatorDocumentReference VersionID',
    )
    def UBL_CR_087(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-088]-A UBL invoice should not include the OriginatorDocumentReference DocumentStatusCode',
    )
    def UBL_CR_088(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-089]-A UBL invoice should not include the OriginatorDocumentReference DocumentDescription',
    )
    def UBL_CR_089(self, ev):
        # not(cac:OriginatorDocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-090]-A UBL invoice should not include the OriginatorDocumentReference Attachment',
    )
    def UBL_CR_090(self, ev):
        # not(cac:OriginatorDocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-091]-A UBL invoice should not include the OriginatorDocumentReference ValidityPeriod',
    )
    def UBL_CR_091(self, ev):
        # not(cac:OriginatorDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-092]-A UBL invoice should not include the OriginatorDocumentReference IssuerParty',
    )
    def UBL_CR_092(self, ev):
        # not(cac:OriginatorDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-093]-A UBL invoice should not include the OriginatorDocumentReference ResultOfVerification',
    )
    def UBL_CR_093(self, ev):
        # not(cac:OriginatorDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:OriginatorDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-094]-A UBL invoice should not include the ContractDocumentReference CopyIndicator',
    )
    def UBL_CR_094(self, ev):
        # not(cac:ContractDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-095]-A UBL invoice should not include the ContractDocumentReference UUID',
    )
    def UBL_CR_095(self, ev):
        # not(cac:ContractDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-096]-A UBL invoice should not include the ContractDocumentReference IssueDate',
    )
    def UBL_CR_096(self, ev):
        # not(cac:ContractDocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-097]-A UBL invoice should not include the ContractDocumentReference IssueTime',
    )
    def UBL_CR_097(self, ev):
        # not(cac:ContractDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-098]-A UBL invoice should not include the ContractDocumentReference DocumentTypeCode',
    )
    def UBL_CR_098(self, ev):
        # not(cac:ContractDocumentReference/cbc:DocumentTypeCode)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:DocumentTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-099]-A UBL invoice should not include the ContractDocumentReference DocumentType',
    )
    def UBL_CR_099(self, ev):
        # not(cac:ContractDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-100]-A UBL invoice should not include the ContractDocumentReference Xpath',
    )
    def UBL_CR_100(self, ev):
        # not(cac:ContractDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-101]-A UBL invoice should not include the ContractDocumentReference LanguageID',
    )
    def UBL_CR_101(self, ev):
        # not(cac:ContractDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-102]-A UBL invoice should not include the ContractDocumentReference LocaleCode',
    )
    def UBL_CR_102(self, ev):
        # not(cac:ContractDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-103]-A UBL invoice should not include the ContractDocumentReference VersionID',
    )
    def UBL_CR_103(self, ev):
        # not(cac:ContractDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-104]-A UBL invoice should not include the ContractDocumentReference DocumentStatusCode',
    )
    def UBL_CR_104(self, ev):
        # not(cac:ContractDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-105]-A UBL invoice should not include the ContractDocumentReference DocumentDescription',
    )
    def UBL_CR_105(self, ev):
        # not(cac:ContractDocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:ContractDocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-106]-A UBL invoice should not include the ContractDocumentReference Attachment',
    )
    def UBL_CR_106(self, ev):
        # not(cac:ContractDocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:ContractDocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-107]-A UBL invoice should not include the ContractDocumentReference ValidityPeriod',
    )
    def UBL_CR_107(self, ev):
        # not(cac:ContractDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:ContractDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-108]-A UBL invoice should not include the ContractDocumentReference IssuerParty',
    )
    def UBL_CR_108(self, ev):
        # not(cac:ContractDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:ContractDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-109]-A UBL invoice should not include the ContractDocumentReference ResultOfVerification',
    )
    def UBL_CR_109(self, ev):
        # not(cac:ContractDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:ContractDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-110]-A UBL invoice should not include the AdditionalDocumentReference CopyIndicator',
    )
    def UBL_CR_110(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-111]-A UBL invoice should not include the AdditionalDocumentReference UUID',
    )
    def UBL_CR_111(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-112]-A UBL invoice should not include the AdditionalDocumentReference IssueDate',
    )
    def UBL_CR_112(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-113]-A UBL invoice should not include the AdditionalDocumentReference IssueTime',
    )
    def UBL_CR_113(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-114]-A UBL invoice should not include the AdditionalDocumentReference DocumentType',
    )
    def UBL_CR_114(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-115]-A UBL invoice should not include the AdditionalDocumentReference Xpath',
    )
    def UBL_CR_115(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-116]-A UBL invoice should not include the AdditionalDocumentReference LanguageID',
    )
    def UBL_CR_116(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-117]-A UBL invoice should not include the AdditionalDocumentReference LocaleCode',
    )
    def UBL_CR_117(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-118]-A UBL invoice should not include the AdditionalDocumentReference VersionID',
    )
    def UBL_CR_118(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-119]-A UBL invoice should not include the AdditionalDocumentReference DocumentStatusCode',
    )
    def UBL_CR_119(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-121]-A UBL invoice should not include the AdditionalDocumentReference Attachment External DocumentHash',
    )
    def UBL_CR_121(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:DocumentHash)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:DocumentHash')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-122]-A UBL invoice should not include the AdditionalDocumentReference Attachment External HashAlgorithmMethod',
    )
    def UBL_CR_122(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:HashAlgorithmMethod)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:HashAlgorithmMethod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-123]-A UBL invoice should not include the AdditionalDocumentReference Attachment External ExpiryDate',
    )
    def UBL_CR_123(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:ExpiryDate)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:ExpiryDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-124]-A UBL invoice should not include the AdditionalDocumentReference Attachment External ExpiryTime',
    )
    def UBL_CR_124(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:ExpiryTime)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:ExpiryTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-125]-A UBL invoice should not include the AdditionalDocumentReference Attachment External MimeCode',
    )
    def UBL_CR_125(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:MimeCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:MimeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-126]-A UBL invoice should not include the AdditionalDocumentReference Attachment External FormatCode',
    )
    def UBL_CR_126(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:FormatCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:FormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-127]-A UBL invoice should not include the AdditionalDocumentReference Attachment External EncodingCode',
    )
    def UBL_CR_127(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:EncodingCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:EncodingCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-128]-A UBL invoice should not include the AdditionalDocumentReference Attachment External CharacterSetCode',
    )
    def UBL_CR_128(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:CharacterSetCode)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:CharacterSetCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-129]-A UBL invoice should not include the AdditionalDocumentReference Attachment External FileName',
    )
    def UBL_CR_129(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:FileName)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:FileName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-130]-A UBL invoice should not include the AdditionalDocumentReference Attachment External Descriprion',
    )
    def UBL_CR_130(self, ev):
        # not(cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:Description)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference/cbc:Description')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-131]-A UBL invoice should not include the AdditionalDocumentReference ValidityPeriod',
    )
    def UBL_CR_131(self, ev):
        # not(cac:AdditionalDocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-132]-A UBL invoice should not include the AdditionalDocumentReference IssuerParty',
    )
    def UBL_CR_132(self, ev):
        # not(cac:AdditionalDocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-133]-A UBL invoice should not include the AdditionalDocumentReference ResultOfVerification',
    )
    def UBL_CR_133(self, ev):
        # not(cac:AdditionalDocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-134]-A UBL invoice should not include the ProjectReference UUID',
    )
    def UBL_CR_134(self, ev):
        # not(cac:ProjectReference/cbc:UUID)
        return not self._exists(ev, 'cac:ProjectReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-135]-A UBL invoice should not include the ProjectReference IssueDate',
    )
    def UBL_CR_135(self, ev):
        # not(cac:ProjectReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:ProjectReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-136]-A UBL invoice should not include the ProjectReference WorkPhaseReference',
    )
    def UBL_CR_136(self, ev):
        # not(cac:ProjectReference/cac:WorkPhaseReference)
        return not self._exists(ev, 'cac:ProjectReference/cac:WorkPhaseReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-137]-A UBL invoice should not include the Signature',
    )
    def UBL_CR_137(self, ev):
        # not(cac:Signature)
        return not self._exists(ev, 'cac:Signature')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-138]-A UBL invoice should not include the AccountingSupplierParty CustomerAssignedAccountID',
    )
    def UBL_CR_138(self, ev):
        # not(cac:AccountingSupplierParty/cbc:CustomerAssignedAccountID)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cbc:CustomerAssignedAccountID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-139]-A UBL invoice should not include the AccountingSupplierParty AdditionalAccountID',
    )
    def UBL_CR_139(self, ev):
        # not(cac:AccountingSupplierParty/cbc:AdditionalAccountID)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cbc:AdditionalAccountID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-140]-A UBL invoice should not include the AccountingSupplierParty DataSendingCapability',
    )
    def UBL_CR_140(self, ev):
        # not(cac:AccountingSupplierParty/cbc:DataSendingCapability)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cbc:DataSendingCapability')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-141]-A UBL invoice should not include the AccountingSupplierParty Party MarkCareIndicator',
    )
    def UBL_CR_141(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cbc:MarkCareIndicator)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cbc:MarkCareIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-142]-A UBL invoice should not include the AccountingSupplierParty Party MarkAttentionIndicator',
    )
    def UBL_CR_142(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cbc:MarkAttentionIndicator)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cbc:MarkAttentionIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-143]-A UBL invoice should not include the AccountingSupplierParty Party WebsiteURI',
    )
    def UBL_CR_143(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cbc:WebsiteURI)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cbc:WebsiteURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-144]-A UBL invoice should not include the AccountingSupplierParty Party LogoReferenceID',
    )
    def UBL_CR_144(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cbc:LogoReferenceID)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cbc:LogoReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-145]-A UBL invoice should not include the AccountingSupplierParty Party IndustryClassificationCode',
    )
    def UBL_CR_145(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cbc:IndustryClassificationCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cbc:IndustryClassificationCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-146]-A UBL invoice should not include the AccountingSupplierParty Party Language',
    )
    def UBL_CR_146(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Language)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Language')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-147]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress ID',
    )
    def UBL_CR_147(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:ID)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-148]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress AddressTypeCode',
    )
    def UBL_CR_148(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:AddressTypeCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:AddressTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-149]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress AddressFormatCode',
    )
    def UBL_CR_149(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:AddressFormatCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:AddressFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-150]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Postbox',
    )
    def UBL_CR_150(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Postbox)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Postbox')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-151]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Floor',
    )
    def UBL_CR_151(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Floor)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Floor')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-152]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Room',
    )
    def UBL_CR_152(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Room)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Room')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-153]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress BlockName',
    )
    def UBL_CR_153(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BlockName)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BlockName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-154]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress BuildingName',
    )
    def UBL_CR_154(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingName)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-155]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress BuildingNumber',
    )
    def UBL_CR_155(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-156]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress InhouseMail',
    )
    def UBL_CR_156(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:InhouseMail)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:InhouseMail')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-157]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Department',
    )
    def UBL_CR_157(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Department)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Department')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-158]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress MarkAttention',
    )
    def UBL_CR_158(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:MarkAttention)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:MarkAttention')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-159]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress MarkCare',
    )
    def UBL_CR_159(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:MarkCare)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:MarkCare')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-160]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress PlotIdentification',
    )
    def UBL_CR_160(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PlotIdentification)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PlotIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-161]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress CitySubdivisionName',
    )
    def UBL_CR_161(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-162]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress CountrySubentityCode',
    )
    def UBL_CR_162(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CountrySubentityCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CountrySubentityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-163]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Region',
    )
    def UBL_CR_163(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Region)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:Region')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-164]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress District',
    )
    def UBL_CR_164(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:District)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:District')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-165]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress TimezoneOffset',
    )
    def UBL_CR_165(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:TimezoneOffset)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:TimezoneOffset')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-166]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress Country Name',
    )
    def UBL_CR_166(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:Name)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-167]-A UBL invoice should not include the AccountingSupplierParty Party PostalAddress LocationCoordinate',
    )
    def UBL_CR_167(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:LocationCoordinate)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:LocationCoordinate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-168]-A UBL invoice should not include the AccountingSupplierParty Party PhysicalLocation',
    )
    def UBL_CR_168(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PhysicalLocation)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PhysicalLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-169]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme RegistrationName',
    )
    def UBL_CR_169(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:RegistrationName)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:RegistrationName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-170]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme TaxLevelCode',
    )
    def UBL_CR_170(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:TaxLevelCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:TaxLevelCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-171]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme ExemptionReasonCode',
    )
    def UBL_CR_171(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReasonCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-172]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme ExemptionReason',
    )
    def UBL_CR_172(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReason)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-173]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme RegistrationAddress',
    )
    def UBL_CR_173(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-174]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme TaxScheme Name',
    )
    def UBL_CR_174(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-175]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme TaxScheme TaxTypeCode',
    )
    def UBL_CR_175(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-176]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme TaxScheme CurrencyCode',
    )
    def UBL_CR_176(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-177]-A UBL invoice should not include the AccountingSupplierParty Party PartyTaxScheme TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_177(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-178]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity RegistrationDate',
    )
    def UBL_CR_178(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationDate)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-179]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity RegistrationExpirationDate',
    )
    def UBL_CR_179(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationExpirationDate)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationExpirationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-180]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity CompanyLegalFormCode',
    )
    def UBL_CR_180(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalFormCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalFormCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-181]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity SoleProprietorshipIndicator',
    )
    def UBL_CR_181(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-182]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity CompanyLiquidationStatusCode',
    )
    def UBL_CR_182(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-183]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity CorporateStockAmount',
    )
    def UBL_CR_183(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CorporateStockAmount)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CorporateStockAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-184]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity FullyPaidSharesIndicator',
    )
    def UBL_CR_184(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-185]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity RegistrationAddress',
    )
    def UBL_CR_185(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-186]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity CorporateRegistrationScheme',
    )
    def UBL_CR_186(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:CorporateRegistrationScheme)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:CorporateRegistrationScheme')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-187]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity HeadOfficeParty',
    )
    def UBL_CR_187(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:HeadOfficeParty)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:HeadOfficeParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-188]-A UBL invoice should not include the AccountingSupplierParty Party PartyLegalEntity ShareholderParty',
    )
    def UBL_CR_188(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:ShareholderParty)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cac:ShareholderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-189]-A UBL invoice should not include the AccountingSupplierParty Party Contact ID',
    )
    def UBL_CR_189(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ID)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-190]-A UBL invoice should not include the AccountingSupplierParty Party Contact Telefax',
    )
    def UBL_CR_190(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Telefax)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Telefax')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-191]-A UBL invoice should not include the AccountingSupplierParty Party Contact Note',
    )
    def UBL_CR_191(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Note)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Contact/cbc:Note')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-192]-A UBL invoice should not include the AccountingSupplierParty Party Contact OtherCommunication',
    )
    def UBL_CR_192(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Contact/cac:OtherCommunication)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Contact/cac:OtherCommunication')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-193]-A UBL invoice should not include the AccountingSupplierParty Party Person',
    )
    def UBL_CR_193(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:Person)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:Person')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-194]-A UBL invoice should not include the AccountingSupplierParty Party AgentParty',
    )
    def UBL_CR_194(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:AgentParty)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:AgentParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-195]-A UBL invoice should not include the AccountingSupplierParty Party ServiceProviderParty',
    )
    def UBL_CR_195(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:ServiceProviderParty)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:ServiceProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-196]-A UBL invoice should not include the AccountingSupplierParty Party PowerOfAttorney',
    )
    def UBL_CR_196(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:PowerOfAttorney)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:PowerOfAttorney')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-197]-A UBL invoice should not include the AccountingSupplierParty Party FinancialAccount',
    )
    def UBL_CR_197(self, ev):
        # not(cac:AccountingSupplierParty/cac:Party/cac:FinancialAccount)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:Party/cac:FinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-198]-A UBL invoice should not include the AccountingSupplierParty DespatchContact',
    )
    def UBL_CR_198(self, ev):
        # not(cac:AccountingSupplierParty/cac:DespatchContact)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:DespatchContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-199]-A UBL invoice should not include the AccountingSupplierParty AccountingContact',
    )
    def UBL_CR_199(self, ev):
        # not(cac:AccountingSupplierParty/cac:AccountingContact)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:AccountingContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-200]-A UBL invoice should not include the AccountingSupplierParty SellerContact',
    )
    def UBL_CR_200(self, ev):
        # not(cac:AccountingSupplierParty/cac:SellerContact)
        return not self._exists(ev, 'cac:AccountingSupplierParty/cac:SellerContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-201]-A UBL invoice should not include the AccountingCustomerParty CustomerAssignedAccountID',
    )
    def UBL_CR_201(self, ev):
        # not(cac:AccountingCustomerParty/cbc:CustomerAssignedAccountID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cbc:CustomerAssignedAccountID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-202]-A UBL invoice should not include the AccountingCustomerParty SupplierAssignedAccountID',
    )
    def UBL_CR_202(self, ev):
        # not(cac:AccountingCustomerParty/cbc:SupplierAssignedAccountID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cbc:SupplierAssignedAccountID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-203]-A UBL invoice should not include the AccountingCustomerParty AdditionalAccountID',
    )
    def UBL_CR_203(self, ev):
        # not(cac:AccountingCustomerParty/cbc:AdditionalAccountID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cbc:AdditionalAccountID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-204]-A UBL invoice should not include the AccountingCustomerParty Party MarkCareIndicator',
    )
    def UBL_CR_204(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cbc:MarkCareIndicator)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cbc:MarkCareIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-205]-A UBL invoice should not include the AccountingCustomerParty Party MarkAttentionIndicator',
    )
    def UBL_CR_205(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cbc:MarkAttentionIndicator)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cbc:MarkAttentionIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-206]-A UBL invoice should not include the AccountingCustomerParty Party WebsiteURI',
    )
    def UBL_CR_206(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cbc:WebsiteURI)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cbc:WebsiteURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-207]-A UBL invoice should not include the AccountingCustomerParty Party LogoReferenceID',
    )
    def UBL_CR_207(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cbc:LogoReferenceID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cbc:LogoReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-208]-A UBL invoice should not include the AccountingCustomerParty Party IndustryClassificationCode',
    )
    def UBL_CR_208(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cbc:IndustryClassificationCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cbc:IndustryClassificationCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-209]-A UBL invoice should not include the AccountingCustomerParty Party Language',
    )
    def UBL_CR_209(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Language)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Language')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-210]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress ID',
    )
    def UBL_CR_210(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:ID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-211]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress AddressTypeCode',
    )
    def UBL_CR_211(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:AddressTypeCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:AddressTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-212]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress AddressFormatCode',
    )
    def UBL_CR_212(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:AddressFormatCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:AddressFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-213]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Postbox',
    )
    def UBL_CR_213(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Postbox)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Postbox')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-214]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Floor',
    )
    def UBL_CR_214(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Floor)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Floor')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-215]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Room',
    )
    def UBL_CR_215(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Room)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Room')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-216]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress BlockName',
    )
    def UBL_CR_216(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BlockName)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BlockName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-217]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress BuildingName',
    )
    def UBL_CR_217(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingName)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-218]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress BuildingNumber',
    )
    def UBL_CR_218(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-219]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress InhouseMail',
    )
    def UBL_CR_219(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:InhouseMail)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:InhouseMail')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-220]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Department',
    )
    def UBL_CR_220(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Department)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Department')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-221]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress MarkAttention',
    )
    def UBL_CR_221(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:MarkAttention)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:MarkAttention')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-222]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress MarkCare',
    )
    def UBL_CR_222(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:MarkCare)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:MarkCare')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-223]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress PlotIdentification',
    )
    def UBL_CR_223(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:PlotIdentification)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:PlotIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-224]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress CitySubdivisionName',
    )
    def UBL_CR_224(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-225]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress CountrySubentityCode',
    )
    def UBL_CR_225(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CountrySubentityCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CountrySubentityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-226]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Region',
    )
    def UBL_CR_226(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Region)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:Region')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-227]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress District',
    )
    def UBL_CR_227(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:District)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:District')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-228]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress TimezoneOffset',
    )
    def UBL_CR_228(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:TimezoneOffset)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:TimezoneOffset')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-229]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress Country Name',
    )
    def UBL_CR_229(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:Name)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-230]-A UBL invoice should not include the AccountingCustomerParty Party PostalAddress LocationCoordinate',
    )
    def UBL_CR_230(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:LocationCoordinate)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:LocationCoordinate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-231]-A UBL invoice should not include the AccountingCustomerParty Party PhysicalLocation',
    )
    def UBL_CR_231(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PhysicalLocation)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PhysicalLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-232]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme RegistrationName',
    )
    def UBL_CR_232(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:RegistrationName)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:RegistrationName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-233]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme TaxLevelCode',
    )
    def UBL_CR_233(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:TaxLevelCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:TaxLevelCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-234]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme ExemptionReasonCode',
    )
    def UBL_CR_234(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReasonCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-235]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme ExemptionReason',
    )
    def UBL_CR_235(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReason)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:ExemptionReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-236]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme RegistrationAddress',
    )
    def UBL_CR_236(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-237]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme TaxScheme Name',
    )
    def UBL_CR_237(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-238]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme TaxScheme TaxTypeCode',
    )
    def UBL_CR_238(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-239]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme TaxScheme CurrencyCode',
    )
    def UBL_CR_239(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-240]-A UBL invoice should not include the AccountingCustomerParty Party PartyTaxScheme TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_240(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-241]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity RegistrationDate',
    )
    def UBL_CR_241(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationDate)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-242]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity RegistrationExpirationDate',
    )
    def UBL_CR_242(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationExpirationDate)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationExpirationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-243]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity CompanyLegalFormCode',
    )
    def UBL_CR_243(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalFormCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalFormCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-244]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity CompanyLegalForm',
    )
    def UBL_CR_244(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalForm)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalForm')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-245]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity SoleProprietorshipIndicator',
    )
    def UBL_CR_245(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-246]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity CompanyLiquidationStatusCode',
    )
    def UBL_CR_246(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-247]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity CorporateStockAmount',
    )
    def UBL_CR_247(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CorporateStockAmount)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CorporateStockAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-248]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity FullyPaidSharesIndicator',
    )
    def UBL_CR_248(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-249]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity RegistrationAddress',
    )
    def UBL_CR_249(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-250]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity CorporateRegistrationScheme',
    )
    def UBL_CR_250(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:CorporateRegistrationScheme)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:CorporateRegistrationScheme')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-251]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity HeadOfficeParty',
    )
    def UBL_CR_251(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:HeadOfficeParty)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:HeadOfficeParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-252]-A UBL invoice should not include the AccountingCustomerParty Party PartyLegalEntity ShareholderParty',
    )
    def UBL_CR_252(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:ShareholderParty)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cac:ShareholderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-253]-A UBL invoice should not include the AccountingCustomerParty Party Contact ID',
    )
    def UBL_CR_253(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:ID)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-254]-A UBL invoice should not include the AccountingCustomerParty Party Contact Telefax',
    )
    def UBL_CR_254(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:Telefax)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:Telefax')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-255]-A UBL invoice should not include the AccountingCustomerParty Party Contact Note',
    )
    def UBL_CR_255(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:Note)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Contact/cbc:Note')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-256]-A UBL invoice should not include the AccountingCustomerParty Party Contact OtherCommunication',
    )
    def UBL_CR_256(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Contact/cac:OtherCommunication)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Contact/cac:OtherCommunication')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-257]-A UBL invoice should not include the AccountingCustomerParty Party Person',
    )
    def UBL_CR_257(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:Person)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:Person')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-258]-A UBL invoice should not include the AccountingCustomerParty Party AgentParty',
    )
    def UBL_CR_258(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:AgentParty)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:AgentParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-259]-A UBL invoice should not include the AccountingCustomerParty Party ServiceProviderParty',
    )
    def UBL_CR_259(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:ServiceProviderParty)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:ServiceProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-260]-A UBL invoice should not include the AccountingCustomerParty Party PowerOfAttorney',
    )
    def UBL_CR_260(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:PowerOfAttorney)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:PowerOfAttorney')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-261]-A UBL invoice should not include the AccountingCustomerParty Party FinancialAccount',
    )
    def UBL_CR_261(self, ev):
        # not(cac:AccountingCustomerParty/cac:Party/cac:FinancialAccount)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:Party/cac:FinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-262]-A UBL invoice should not include the AccountingCustomerParty DeliveryContact',
    )
    def UBL_CR_262(self, ev):
        # not(cac:AccountingCustomerParty/cac:DeliveryContact)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:DeliveryContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-263]-A UBL invoice should not include the AccountingCustomerParty AccountingContact',
    )
    def UBL_CR_263(self, ev):
        # not(cac:AccountingCustomerParty/cac:AccountingContact)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:AccountingContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-264]-A UBL invoice should not include the AccountingCustomerParty BuyerContact',
    )
    def UBL_CR_264(self, ev):
        # not(cac:AccountingCustomerParty/cac:BuyerContact)
        return not self._exists(ev, 'cac:AccountingCustomerParty/cac:BuyerContact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-265]-A UBL invoice should not include the PayeeParty MarkCareIndicator',
    )
    def UBL_CR_265(self, ev):
        # not(cac:PayeeParty/cbc:MarkCareIndicator)
        return not self._exists(ev, 'cac:PayeeParty/cbc:MarkCareIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-266]-A UBL invoice should not include the PayeeParty MarkAttentionIndicator',
    )
    def UBL_CR_266(self, ev):
        # not(cac:PayeeParty/cbc:MarkAttentionIndicator)
        return not self._exists(ev, 'cac:PayeeParty/cbc:MarkAttentionIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-267]-A UBL invoice should not include the PayeeParty WebsiteURI',
    )
    def UBL_CR_267(self, ev):
        # not(cac:PayeeParty/cbc:WebsiteURI)
        return not self._exists(ev, 'cac:PayeeParty/cbc:WebsiteURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-268]-A UBL invoice should not include the PayeeParty LogoReferenceID',
    )
    def UBL_CR_268(self, ev):
        # not(cac:PayeeParty/cbc:LogoReferenceID)
        return not self._exists(ev, 'cac:PayeeParty/cbc:LogoReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-269]-A UBL invoice should not include the PayeeParty EndpointID',
    )
    def UBL_CR_269(self, ev):
        # not(cac:PayeeParty/cbc:EndpointID)
        return not self._exists(ev, 'cac:PayeeParty/cbc:EndpointID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-270]-A UBL invoice should not include the PayeeParty IndustryClassificationCode',
    )
    def UBL_CR_270(self, ev):
        # not(cac:PayeeParty/cbc:IndustryClassificationCode)
        return not self._exists(ev, 'cac:PayeeParty/cbc:IndustryClassificationCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-271]-A UBL invoice should not include the PayeeParty Language',
    )
    def UBL_CR_271(self, ev):
        # not(cac:PayeeParty/cac:Language)
        return not self._exists(ev, 'cac:PayeeParty/cac:Language')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-272]-A UBL invoice should not include the PayeeParty PostalAddress',
    )
    def UBL_CR_272(self, ev):
        # not(cac:PayeeParty/cac:PostalAddress)
        return not self._exists(ev, 'cac:PayeeParty/cac:PostalAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-273]-A UBL invoice should not include the PayeeParty PhysicalLocation',
    )
    def UBL_CR_273(self, ev):
        # not(cac:PayeeParty/cac:PhysicalLocation)
        return not self._exists(ev, 'cac:PayeeParty/cac:PhysicalLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-274]-A UBL invoice should not include the PayeeParty PartyTaxScheme',
    )
    def UBL_CR_274(self, ev):
        # not(cac:PayeeParty/cac:PartyTaxScheme)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyTaxScheme')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-275]-A UBL invoice should not include the PayeeParty PartyLegalEntity RegistrationName',
    )
    def UBL_CR_275(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationName)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-276]-A UBL invoice should not include the PayeeParty PartyLegalEntity RegistrationDate',
    )
    def UBL_CR_276(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationDate)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-277]-A UBL invoice should not include the PayeeParty PartyLegalEntity RegistrationExpirationDate',
    )
    def UBL_CR_277(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationExpirationDate)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:RegistrationExpirationDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-278]-A UBL invoice should not include the PayeeParty PartyLegalEntity CompanyLegalFormCode',
    )
    def UBL_CR_278(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLegalFormCode)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLegalFormCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-279]-A UBL invoice should not include the PayeeParty PartyLegalEntity CompanyLegalForm',
    )
    def UBL_CR_279(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLegalForm)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLegalForm')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-280]-A UBL invoice should not include the PayeeParty PartyLegalEntity SoleProprietorshipIndicator',
    )
    def UBL_CR_280(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:SoleProprietorshipIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-281]-A UBL invoice should not include the PayeeParty PartyLegalEntity CompanyLiquidationStatusCode',
    )
    def UBL_CR_281(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:CompanyLiquidationStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-282]-A UBL invoice should not include the PayeeParty PartyLegalEntity CorporateStockAmount',
    )
    def UBL_CR_282(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:CorporateStockAmount)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:CorporateStockAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-283]-A UBL invoice should not include the PayeeParty PartyLegalEntity FullyPaidSharesIndicator',
    )
    def UBL_CR_283(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cbc:FullyPaidSharesIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-284]-A UBL invoice should not include the PayeeParty PartyLegalEntity RegistrationAddress',
    )
    def UBL_CR_284(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-285]-A UBL invoice should not include the PayeeParty PartyLegalEntity CorporateRegistrationScheme',
    )
    def UBL_CR_285(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cac:CorporateRegistrationScheme)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cac:CorporateRegistrationScheme')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-286]-A UBL invoice should not include the PayeeParty PartyLegalEntity HeadOfficeParty',
    )
    def UBL_CR_286(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cac:HeadOfficeParty)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cac:HeadOfficeParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-287]-A UBL invoice should not include the PayeeParty PartyLegalEntity ShareholderParty',
    )
    def UBL_CR_287(self, ev):
        # not(cac:PayeeParty/cac:PartyLegalEntity/cac:ShareholderParty)
        return not self._exists(ev, 'cac:PayeeParty/cac:PartyLegalEntity/cac:ShareholderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-288]-A UBL invoice should not include the PayeeParty Contact',
    )
    def UBL_CR_288(self, ev):
        # not(cac:PayeeParty/cac:Contact)
        return not self._exists(ev, 'cac:PayeeParty/cac:Contact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-289]-A UBL invoice should not include the PayeeParty Person',
    )
    def UBL_CR_289(self, ev):
        # not(cac:PayeeParty/cac:Person)
        return not self._exists(ev, 'cac:PayeeParty/cac:Person')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-290]-A UBL invoice should not include the PayeeParty AgentParty',
    )
    def UBL_CR_290(self, ev):
        # not(cac:PayeeParty/cac:AgentParty)
        return not self._exists(ev, 'cac:PayeeParty/cac:AgentParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-291]-A UBL invoice should not include the PayeeParty ServiceProviderParty',
    )
    def UBL_CR_291(self, ev):
        # not(cac:PayeeParty/cac:ServiceProviderParty)
        return not self._exists(ev, 'cac:PayeeParty/cac:ServiceProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-292]-A UBL invoice should not include the PayeeParty PowerOfAttorney',
    )
    def UBL_CR_292(self, ev):
        # not(cac:PayeeParty/cac:PowerOfAttorney)
        return not self._exists(ev, 'cac:PayeeParty/cac:PowerOfAttorney')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-293]-A UBL invoice should not include the PayeeParty FinancialAccount',
    )
    def UBL_CR_293(self, ev):
        # not(cac:PayeeParty/cac:FinancialAccount)
        return not self._exists(ev, 'cac:PayeeParty/cac:FinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-294]-A UBL invoice should not include the BuyerCustomerParty',
    )
    def UBL_CR_294(self, ev):
        # not(cac:BuyerCustomerParty)
        return not self._exists(ev, 'cac:BuyerCustomerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-295]-A UBL invoice should not include the SellerSupplierParty',
    )
    def UBL_CR_295(self, ev):
        # not(cac:SellerSupplierParty)
        return not self._exists(ev, 'cac:SellerSupplierParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-296]-A UBL invoice should not include the TaxRepresentativeParty MarkCareIndicator',
    )
    def UBL_CR_296(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:MarkCareIndicator)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:MarkCareIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-297]-A UBL invoice should not include the TaxRepresentativeParty MarkAttentionIndicator',
    )
    def UBL_CR_297(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:MarkAttentionIndicator)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:MarkAttentionIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-298]-A UBL invoice should not include the TaxRepresentativeParty WebsiteURI',
    )
    def UBL_CR_298(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:WebsiteURI)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:WebsiteURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-299]-A UBL invoice should not include the TaxRepresentativeParty LogoReferenceID',
    )
    def UBL_CR_299(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:LogoReferenceID)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:LogoReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-300]-A UBL invoice should not include the TaxRepresentativeParty EndpointID',
    )
    def UBL_CR_300(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:EndpointID)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:EndpointID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-301]-A UBL invoice should not include the TaxRepresentativeParty IndustryClassificationCode',
    )
    def UBL_CR_301(self, ev):
        # not(cac:TaxRepresentativeParty/cbc:IndustryClassificationCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cbc:IndustryClassificationCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-302]-A UBL invoice should not include the TaxRepresentativeParty PartyIdentification',
    )
    def UBL_CR_302(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyIdentification)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-303]-A UBL invoice should not include the TaxRepresentativeParty Language',
    )
    def UBL_CR_303(self, ev):
        # not(cac:TaxRepresentativeParty/cac:Language)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:Language')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-304]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress ID',
    )
    def UBL_CR_304(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:ID)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-305]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress AddressTypeCode',
    )
    def UBL_CR_305(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:AddressTypeCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:AddressTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-306]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress AddressFormatCode',
    )
    def UBL_CR_306(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:AddressFormatCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:AddressFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-307]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Postbox',
    )
    def UBL_CR_307(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Postbox)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Postbox')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-308]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Floor',
    )
    def UBL_CR_308(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Floor)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Floor')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-309]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Room',
    )
    def UBL_CR_309(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Room)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Room')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-310]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress BlockName',
    )
    def UBL_CR_310(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BlockName)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BlockName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-311]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress BuildingName',
    )
    def UBL_CR_311(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BuildingName)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BuildingName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-312]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress BuildingNumber',
    )
    def UBL_CR_312(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BuildingNumber)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:BuildingNumber')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-313]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress InhouseMail',
    )
    def UBL_CR_313(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:InhouseMail)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:InhouseMail')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-314]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Department',
    )
    def UBL_CR_314(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Department)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Department')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-315]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress MarkAttention',
    )
    def UBL_CR_315(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:MarkAttention)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:MarkAttention')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-316]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress MarkCare',
    )
    def UBL_CR_316(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:MarkCare)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:MarkCare')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-317]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress PlotIdentification',
    )
    def UBL_CR_317(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:PlotIdentification)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:PlotIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-318]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress CitySubdivisionName',
    )
    def UBL_CR_318(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:CitySubdivisionName)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:CitySubdivisionName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-319]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress CountrySubentityCode',
    )
    def UBL_CR_319(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:CountrySubentityCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:CountrySubentityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-320]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Region',
    )
    def UBL_CR_320(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Region)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:Region')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-321]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress District',
    )
    def UBL_CR_321(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:District)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:District')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-322]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress TimezoneOffset',
    )
    def UBL_CR_322(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cbc:TimezoneOffset)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cbc:TimezoneOffset')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-323]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress Country Name',
    )
    def UBL_CR_323(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cac:Country/cbc:Name)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cac:Country/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-324]-A UBL invoice should not include the TaxRepresentativeParty PostalAddress LocationCoordinate',
    )
    def UBL_CR_324(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PostalAddress/cac:LocationCoordinate)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PostalAddress/cac:LocationCoordinate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-325]-A UBL invoice should not include the TaxRepresentativeParty PhysicalLocation',
    )
    def UBL_CR_325(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PhysicalLocation)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PhysicalLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-326]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme RegistrationName',
    )
    def UBL_CR_326(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:RegistrationName)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:RegistrationName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-327]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme TaxLevelCode',
    )
    def UBL_CR_327(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:TaxLevelCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:TaxLevelCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-328]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme ExemptionReasonCode',
    )
    def UBL_CR_328(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:ExemptionReasonCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:ExemptionReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-329]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme ExemptionReason',
    )
    def UBL_CR_329(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:ExemptionReason)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:ExemptionReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-330]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme RegistrationAddress',
    )
    def UBL_CR_330(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:RegistrationAddress)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:RegistrationAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-331]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme TaxScheme Name',
    )
    def UBL_CR_331(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-332]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme TaxScheme TaxTypeCode',
    )
    def UBL_CR_332(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-333]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme TaxScheme CurrencyCode',
    )
    def UBL_CR_333(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-334]-A UBL invoice should not include the TaxRepresentativeParty PartyTaxScheme TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_334(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyTaxScheme/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-335]-A UBL invoice should not include the TaxRepresentativeParty PartyLegalEntity',
    )
    def UBL_CR_335(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PartyLegalEntity)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PartyLegalEntity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-336]-A UBL invoice should not include the TaxRepresentativeParty Contact',
    )
    def UBL_CR_336(self, ev):
        # not(cac:TaxRepresentativeParty/cac:Contact)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:Contact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-337]-A UBL invoice should not include the TaxRepresentativeParty Person',
    )
    def UBL_CR_337(self, ev):
        # not(cac:TaxRepresentativeParty/cac:Person)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:Person')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-338]-A UBL invoice should not include the TaxRepresentativeParty AgentParty',
    )
    def UBL_CR_338(self, ev):
        # not(cac:TaxRepresentativeParty/cac:AgentParty)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:AgentParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-339]-A UBL invoice should not include the TaxRepresentativeParty ServiceProviderParty',
    )
    def UBL_CR_339(self, ev):
        # not(cac:TaxRepresentativeParty/cac:ServiceProviderParty)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:ServiceProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-340]-A UBL invoice should not include the TaxRepresentativeParty PowerOfAttorney',
    )
    def UBL_CR_340(self, ev):
        # not(cac:TaxRepresentativeParty/cac:PowerOfAttorney)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:PowerOfAttorney')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-341]-A UBL invoice should not include the TaxRepresentativeParty FinancialAccount',
    )
    def UBL_CR_341(self, ev):
        # not(cac:TaxRepresentativeParty/cac:FinancialAccount)
        return not self._exists(ev, 'cac:TaxRepresentativeParty/cac:FinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-342]-A UBL invoice should not include the Delivery ID',
    )
    def UBL_CR_342(self, ev):
        # not(cac:Delivery/cbc:ID)
        return not self._exists(ev, 'cac:Delivery/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-343]-A UBL invoice should not include the Delivery Quantity',
    )
    def UBL_CR_343(self, ev):
        # not(cac:Delivery/cbc:Quantity)
        return not self._exists(ev, 'cac:Delivery/cbc:Quantity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-344]-A UBL invoice should not include the Delivery MinimumQuantity',
    )
    def UBL_CR_344(self, ev):
        # not(cac:Delivery/cbc:MinimumQuantity)
        return not self._exists(ev, 'cac:Delivery/cbc:MinimumQuantity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-345]-A UBL invoice should not include the Delivery MaximumQuantity',
    )
    def UBL_CR_345(self, ev):
        # not(cac:Delivery/cbc:MaximumQuantity)
        return not self._exists(ev, 'cac:Delivery/cbc:MaximumQuantity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-346]-A UBL invoice should not include the Delivery ActualDeliveryTime',
    )
    def UBL_CR_346(self, ev):
        # not(cac:Delivery/cbc:ActualDeliveryTime)
        return not self._exists(ev, 'cac:Delivery/cbc:ActualDeliveryTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-347]-A UBL invoice should not include the Delivery LatestDeliveryDate',
    )
    def UBL_CR_347(self, ev):
        # not(cac:Delivery/cbc:LatestDeliveryDate)
        return not self._exists(ev, 'cac:Delivery/cbc:LatestDeliveryDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-348]-A UBL invoice should not include the Delivery LatestDeliveryTime',
    )
    def UBL_CR_348(self, ev):
        # not(cac:Delivery/cbc:LatestDeliveryTime)
        return not self._exists(ev, 'cac:Delivery/cbc:LatestDeliveryTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-349]-A UBL invoice should not include the Delivery ReleaseID',
    )
    def UBL_CR_349(self, ev):
        # not(cac:Delivery/cbc:ReleaseID)
        return not self._exists(ev, 'cac:Delivery/cbc:ReleaseID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-350]-A UBL invoice should not include the Delivery TrackingID',
    )
    def UBL_CR_350(self, ev):
        # not(cac:Delivery/cbc:TrackingID)
        return not self._exists(ev, 'cac:Delivery/cbc:TrackingID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-351]-A UBL invoice should not include the Delivery DeliveryLocation Description',
    )
    def UBL_CR_351(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:Description)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:Description')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-352]-A UBL invoice should not include the Delivery DeliveryLocation Conditions',
    )
    def UBL_CR_352(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:Conditions)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:Conditions')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-353]-A UBL invoice should not include the Delivery DeliveryLocation CountrySubentity',
    )
    def UBL_CR_353(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:CountrySubentity)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:CountrySubentity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-354]-A UBL invoice should not include the Delivery DeliveryLocation CountrySubentityCode',
    )
    def UBL_CR_354(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:CountrySubentityCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:CountrySubentityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-355]-A UBL invoice should not include the Delivery DeliveryLocation LocationTypeCode',
    )
    def UBL_CR_355(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:LocationTypeCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:LocationTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-356]-A UBL invoice should not include the Delivery DeliveryLocation InformationURI',
    )
    def UBL_CR_356(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:InformationURI)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:InformationURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-357]-A UBL invoice should not include the Delivery DeliveryLocation Name',
    )
    def UBL_CR_357(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cbc:Name)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-358]-A UBL invoice should not include the Delivery DeliveryLocation ValidityPeriod',
    )
    def UBL_CR_358(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-359]-A UBL invoice should not include the Delivery DeliveryLocation Address ID',
    )
    def UBL_CR_359(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:ID)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-360]-A UBL invoice should not include the Delivery DeliveryLocation Address AddressTypeCode',
    )
    def UBL_CR_360(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:AddressTypeCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:AddressTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-361]-A UBL invoice should not include the Delivery DeliveryLocation Address AddressFormatCode',
    )
    def UBL_CR_361(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:AddressFormatCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:AddressFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-362]-A UBL invoice should not include the Delivery DeliveryLocation Address Postbox',
    )
    def UBL_CR_362(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Postbox)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Postbox')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-363]-A UBL invoice should not include the Delivery DeliveryLocation Address Floor',
    )
    def UBL_CR_363(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Floor)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Floor')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-364]-A UBL invoice should not include the Delivery DeliveryLocation Address Room',
    )
    def UBL_CR_364(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Room)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Room')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-365]-A UBL invoice should not include the Delivery DeliveryLocation Address BlockName',
    )
    def UBL_CR_365(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BlockName)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BlockName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-366]-A UBL invoice should not include the Delivery DeliveryLocation Address BuildingName',
    )
    def UBL_CR_366(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BuildingName)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BuildingName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-367]-A UBL invoice should not include the Delivery DeliveryLocation Address BuildingNumber',
    )
    def UBL_CR_367(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BuildingNumber)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:BuildingNumber')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-368]-A UBL invoice should not include the Delivery DeliveryLocation Address InhouseMail',
    )
    def UBL_CR_368(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:InhouseMail)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:InhouseMail')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-369]-A UBL invoice should not include the Delivery DeliveryLocation Address Department',
    )
    def UBL_CR_369(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Department)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Department')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-370]-A UBL invoice should not include the Delivery DeliveryLocation Address MarkAttention',
    )
    def UBL_CR_370(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:MarkAttention)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:MarkAttention')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-371]-A UBL invoice should not include the Delivery DeliveryLocation Address MarkCare',
    )
    def UBL_CR_371(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:MarkCare)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:MarkCare')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-372]-A UBL invoice should not include the Delivery DeliveryLocation Address PlotIdentification',
    )
    def UBL_CR_372(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:PlotIdentification)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:PlotIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-373]-A UBL invoice should not include the Delivery DeliveryLocation Address CitySubdivisionName',
    )
    def UBL_CR_373(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:CitySubdivisionName)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:CitySubdivisionName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-374]-A UBL invoice should not include the Delivery DeliveryLocation Address CountrySubentityCode',
    )
    def UBL_CR_374(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:CountrySubentityCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:CountrySubentityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-375]-A UBL invoice should not include the Delivery DeliveryLocation Address Region',
    )
    def UBL_CR_375(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Region)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:Region')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-376]-A UBL invoice should not include the Delivery DeliveryLocation Address District',
    )
    def UBL_CR_376(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:District)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:District')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-377]-A UBL invoice should not include the Delivery DeliveryLocation Address TimezoneOffset',
    )
    def UBL_CR_377(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:TimezoneOffset)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cbc:TimezoneOffset')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-378]-A UBL invoice should not include the Delivery DeliveryLocation Address Country Name',
    )
    def UBL_CR_378(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cac:Country/cbc:Name)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cac:Country/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-379]-A UBL invoice should not include the Delivery DeliveryLocation Address LocationCoordinate',
    )
    def UBL_CR_379(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:Address/cac:LocationCoordinate)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:Address/cac:LocationCoordinate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-380]-A UBL invoice should not include the Delivery DeliveryLocation SubsidiaryLocation',
    )
    def UBL_CR_380(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:SubsidiaryLocation)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:SubsidiaryLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-381]-A UBL invoice should not include the Delivery DeliveryLocation LocationCoordinate',
    )
    def UBL_CR_381(self, ev):
        # not(cac:Delivery/cac:DeliveryLocation/cac:LocationCoordinate)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryLocation/cac:LocationCoordinate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-382]-A UBL invoice should not include the Delivery AlternativeDeliveryLocation',
    )
    def UBL_CR_382(self, ev):
        # not(cac:Delivery/cac:AlternativeDeliveryLocation)
        return not self._exists(ev, 'cac:Delivery/cac:AlternativeDeliveryLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-383]-A UBL invoice should not include the Delivery RequestedDeliveryPeriod',
    )
    def UBL_CR_383(self, ev):
        # not(cac:Delivery/cac:RequestedDeliveryPeriod)
        return not self._exists(ev, 'cac:Delivery/cac:RequestedDeliveryPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-384]-A UBL invoice should not include the Delivery EstimatedDeliveryPeriod',
    )
    def UBL_CR_384(self, ev):
        # not(cac:Delivery/cac:EstimatedDeliveryPeriod)
        return not self._exists(ev, 'cac:Delivery/cac:EstimatedDeliveryPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-385]-A UBL invoice should not include the Delivery CarrierParty',
    )
    def UBL_CR_385(self, ev):
        # not(cac:Delivery/cac:CarrierParty)
        return not self._exists(ev, 'cac:Delivery/cac:CarrierParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-386]-A UBL invoice should not include the DeliveryParty MarkCareIndicator',
    )
    def UBL_CR_386(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:MarkCareIndicator)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:MarkCareIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-387]-A UBL invoice should not include the DeliveryParty MarkAttentionIndicator',
    )
    def UBL_CR_387(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:MarkAttentionIndicator)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:MarkAttentionIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-388]-A UBL invoice should not include the DeliveryParty WebsiteURI',
    )
    def UBL_CR_388(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:WebsiteURI)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:WebsiteURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-389]-A UBL invoice should not include the DeliveryParty LogoReferenceID',
    )
    def UBL_CR_389(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:LogoReferenceID)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:LogoReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-390]-A UBL invoice should not include the DeliveryParty EndpointID',
    )
    def UBL_CR_390(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:EndpointID)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:EndpointID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-391]-A UBL invoice should not include the DeliveryParty IndustryClassificationCode',
    )
    def UBL_CR_391(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cbc:IndustryClassificationCode)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cbc:IndustryClassificationCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-392]-A UBL invoice should not include the DeliveryParty PartyIdentification',
    )
    def UBL_CR_392(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PartyIdentification)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PartyIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-393]-A UBL invoice should not include the DeliveryParty Language',
    )
    def UBL_CR_393(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:Language)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:Language')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-394]-A UBL invoice should not include the DeliveryParty PostalAddress',
    )
    def UBL_CR_394(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PostalAddress)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PostalAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-395]-A UBL invoice should not include the DeliveryParty PhysicalLocation',
    )
    def UBL_CR_395(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PhysicalLocation)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PhysicalLocation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-396]-A UBL invoice should not include the DeliveryParty PartyTaxScheme',
    )
    def UBL_CR_396(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PartyTaxScheme)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PartyTaxScheme')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-397]-A UBL invoice should not include the DeliveryParty PartyLegalEntity',
    )
    def UBL_CR_397(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PartyLegalEntity)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PartyLegalEntity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-398]-A UBL invoice should not include the DeliveryParty Contact',
    )
    def UBL_CR_398(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:Contact)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:Contact')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-399]-A UBL invoice should not include the DeliveryParty Person',
    )
    def UBL_CR_399(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:Person)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:Person')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-400]-A UBL invoice should not include the DeliveryParty AgentParty',
    )
    def UBL_CR_400(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:AgentParty)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:AgentParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-401]-A UBL invoice should not include the DeliveryParty ServiceProviderParty',
    )
    def UBL_CR_401(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:ServiceProviderParty)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:ServiceProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-402]-A UBL invoice should not include the DeliveryParty PowerOfAttorney',
    )
    def UBL_CR_402(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:PowerOfAttorney)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:PowerOfAttorney')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-403]-A UBL invoice should not include the DeliveryParty FinancialAccount',
    )
    def UBL_CR_403(self, ev):
        # not(cac:Delivery/cac:DeliveryParty/cac:FinancialAccount)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryParty/cac:FinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-404]-A UBL invoice should not include the Delivery NotifyParty',
    )
    def UBL_CR_404(self, ev):
        # not(cac:Delivery/cac:NotifyParty)
        return not self._exists(ev, 'cac:Delivery/cac:NotifyParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-405]-A UBL invoice should not include the Delivery Despatch',
    )
    def UBL_CR_405(self, ev):
        # not(cac:Delivery/cac:Despatch)
        return not self._exists(ev, 'cac:Delivery/cac:Despatch')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-406]-A UBL invoice should not include the Delivery DeliveryTerms',
    )
    def UBL_CR_406(self, ev):
        # not(cac:Delivery/cac:DeliveryTerms)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryTerms')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-407]-A UBL invoice should not include the Delivery MinimumDeliveryUnit',
    )
    def UBL_CR_407(self, ev):
        # not(cac:Delivery/cac:MinimumDeliveryUnit)
        return not self._exists(ev, 'cac:Delivery/cac:MinimumDeliveryUnit')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-408]-A UBL invoice should not include the Delivery MaximumDeliveryUnit',
    )
    def UBL_CR_408(self, ev):
        # not(cac:Delivery/cac:MaximumDeliveryUnit)
        return not self._exists(ev, 'cac:Delivery/cac:MaximumDeliveryUnit')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-409]-A UBL invoice should not include the Delivery Shipment',
    )
    def UBL_CR_409(self, ev):
        # not(cac:Delivery/cac:Shipment)
        return not self._exists(ev, 'cac:Delivery/cac:Shipment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-410]-A UBL invoice should not include the DeliveryTerms',
    )
    def UBL_CR_410(self, ev):
        # not(cac:DeliveryTerms)
        return not self._exists(ev, 'cac:DeliveryTerms')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-411]-A UBL invoice should not include the PaymentMeans ID',
    )
    def UBL_CR_411(self, ev):
        # not(cac:PaymentMeans/cbc:ID)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-412]-A UBL invoice should not include the PaymentMeans PaymentDueDate',
    )
    def UBL_CR_412(self, ev):
        return ev.xpath(ev.node, 'not(cac:PaymentMeans/cbc:PaymentDueDate) or ../cn:CreditNote')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-413]-A UBL invoice should not include the PaymentMeans PaymentChannelCode',
    )
    def UBL_CR_413(self, ev):
        # not(cac:PaymentMeans/cbc:PaymentChannelCode)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:PaymentChannelCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-414]-A UBL invoice should not include the PaymentMeans InstructionID',
    )
    def UBL_CR_414(self, ev):
        # not(cac:PaymentMeans/cbc:InstructionID)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:InstructionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-415]-A UBL invoice should not include the PaymentMeans CardAccount CardTypeCode',
    )
    def UBL_CR_415(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:CardTypeCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:CardTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-416]-A UBL invoice should not include the PaymentMeans CardAccount ValidityStartDate',
    )
    def UBL_CR_416(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:ValidityStartDate)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:ValidityStartDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-417]-A UBL invoice should not include the PaymentMeans CardAccount ExpiryDate',
    )
    def UBL_CR_417(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:ExpiryDate)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:ExpiryDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-418]-A UBL invoice should not include the PaymentMeans CardAccount IssuerID',
    )
    def UBL_CR_418(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:IssuerID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:IssuerID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-419]-A UBL invoice should not include the PaymentMeans CardAccount IssueNumberID',
    )
    def UBL_CR_419(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:IssueNumberID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:IssueNumberID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-420]-A UBL invoice should not include the PaymentMeans CardAccount CV2ID',
    )
    def UBL_CR_420(self, ev):
        return ev.xpath(ev.node, 'not(cac:PaymentMeans/cac:CardAccount/cbc:CV2ID)')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-421]-A UBL invoice should not include the PaymentMeans CardAccount CardChipCode',
    )
    def UBL_CR_421(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:CardChipCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:CardChipCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-422]-A UBL invoice should not include the PaymentMeans CardAccount ChipApplicationID',
    )
    def UBL_CR_422(self, ev):
        # not(cac:PaymentMeans/cac:CardAccount/cbc:ChipApplicationID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CardAccount/cbc:ChipApplicationID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-424]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount AliasName',
    )
    def UBL_CR_424(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AliasName)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AliasName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-425]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount AccountTypeCode',
    )
    def UBL_CR_425(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AccountTypeCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AccountTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-426]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount AccountFormatCode',
    )
    def UBL_CR_426(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AccountFormatCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:AccountFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-427]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount CurrencyCode',
    )
    def UBL_CR_427(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-428]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount PaymentNote',
    )
    def UBL_CR_428(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:PaymentNote)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:PaymentNote')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-429]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount FinancialInstitutionBranch Name',
    )
    def UBL_CR_429(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:Name)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-430]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount FinancialInstitutionBranch FinancialInstitution Name',
    )
    def UBL_CR_430(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:FinancialInstitution/cbc:Name)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:FinancialInstitution/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-431]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount FinancialInstitutionBranch FinancialInstitution Address',
    )
    def UBL_CR_431(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:FinancialInstitution/cac:Address)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:FinancialInstitution/cac:Address')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-432]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount FinancialInstitutionBranch Address',
    )
    def UBL_CR_432(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:Address)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cac:Address')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-433]-A UBL invoice should not include the PaymentMeans PayeeFinancialAccount Country',
    )
    def UBL_CR_433(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:Country)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:Country')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-434]-A UBL invoice should not include the PaymentMeans CreditAccount',
    )
    def UBL_CR_434(self, ev):
        # not(cac:PaymentMeans/cac:CreditAccount)
        return not self._exists(ev, 'cac:PaymentMeans/cac:CreditAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-435]-A UBL invoice should not include the PaymentMeans PaymentMandate MandateTypeCode',
    )
    def UBL_CR_435(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cbc:MandateTypeCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cbc:MandateTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-436]-A UBL invoice should not include the PaymentMeans PaymentMandate MaximumPaymentInstructionsNumeric',
    )
    def UBL_CR_436(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cbc:MaximumPaymentInstructionsNumeric)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cbc:MaximumPaymentInstructionsNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-437]-A UBL invoice should not include the PaymentMeans PaymentMandate MaximumPaidAmount',
    )
    def UBL_CR_437(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cbc:MaximumPaidAmount)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cbc:MaximumPaidAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-438]-A UBL invoice should not include the PaymentMeans PaymentMandate SignatureID',
    )
    def UBL_CR_438(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cbc:SignatureID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cbc:SignatureID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-439]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerParty',
    )
    def UBL_CR_439(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerParty)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-440]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount Name',
    )
    def UBL_CR_440(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:Name)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-441]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount AliasName',
    )
    def UBL_CR_441(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AliasName)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AliasName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-442]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount AccountTypeCode',
    )
    def UBL_CR_442(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AccountTypeCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AccountTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-443]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount AccountFormatCode',
    )
    def UBL_CR_443(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AccountFormatCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:AccountFormatCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-444]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount CurrencyCode',
    )
    def UBL_CR_444(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-445]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount PaymentNote',
    )
    def UBL_CR_445(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:PaymentNote)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:PaymentNote')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-446]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount FinancialInstitutionBranch',
    )
    def UBL_CR_446(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cac:FinancialInstitutionBranch)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cac:FinancialInstitutionBranch')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-447]-A UBL invoice should not include the PaymentMeans PaymentMandate PayerFinancialAccount Country',
    )
    def UBL_CR_447(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cac:Country)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cac:Country')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-448]-A UBL invoice should not include the PaymentMeans PaymentMandate ValidityPeriod',
    )
    def UBL_CR_448(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-449]-A UBL invoice should not include the PaymentMeans PaymentMandate PaymentReversalPeriod',
    )
    def UBL_CR_449(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:PaymentReversalPeriod)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:PaymentReversalPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-450]-A UBL invoice should not include the PaymentMeans PaymentMandate Clause',
    )
    def UBL_CR_450(self, ev):
        # not(cac:PaymentMeans/cac:PaymentMandate/cac:Clause)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PaymentMandate/cac:Clause')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-451]-A UBL invoice should not include the PaymentMeans TradeFinancing',
    )
    def UBL_CR_451(self, ev):
        # not(cac:PaymentMeans/cac:TradeFinancing)
        return not self._exists(ev, 'cac:PaymentMeans/cac:TradeFinancing')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-452]-A UBL invoice should not include the PaymentTerms ID',
    )
    def UBL_CR_452(self, ev):
        # not(cac:PaymentTerms/cbc:ID)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-453]-A UBL invoice should not include the PaymentTerms PaymentMeansID',
    )
    def UBL_CR_453(self, ev):
        # not(cac:PaymentTerms/cbc:PaymentMeansID)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PaymentMeansID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-454]-A UBL invoice should not include the PaymentTerms PrepaidPaymentReferenceID',
    )
    def UBL_CR_454(self, ev):
        # not(cac:PaymentTerms/cbc:PrepaidPaymentReferenceID)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PrepaidPaymentReferenceID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-455]-A UBL invoice should not include the PaymentTerms ReferenceEventCode',
    )
    def UBL_CR_455(self, ev):
        # not(cac:PaymentTerms/cbc:ReferenceEventCode)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:ReferenceEventCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-456]-A UBL invoice should not include the PaymentTerms SettlementDiscountPercent',
    )
    def UBL_CR_456(self, ev):
        # not(cac:PaymentTerms/cbc:SettlementDiscountPercent)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:SettlementDiscountPercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-457]-A UBL invoice should not include the PaymentTerms PenaltySurchargePercent',
    )
    def UBL_CR_457(self, ev):
        # not(cac:PaymentTerms/cbc:PenaltySurchargePercent)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PenaltySurchargePercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-458]-A UBL invoice should not include the PaymentTerms PaymentPercent',
    )
    def UBL_CR_458(self, ev):
        # not(cac:PaymentTerms/cbc:PaymentPercent)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PaymentPercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-459]-A UBL invoice should not include the PaymentTerms Amount',
    )
    def UBL_CR_459(self, ev):
        # not(cac:PaymentTerms/cbc:Amount)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:Amount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-460]-A UBL invoice should not include the PaymentTerms SettlementDiscountAmount',
    )
    def UBL_CR_460(self, ev):
        # not(cac:PaymentTerms/cbc:SettlementDiscountAmount)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:SettlementDiscountAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-461]-A UBL invoice should not include the PaymentTerms PenaltyAmount',
    )
    def UBL_CR_461(self, ev):
        # not(cac:PaymentTerms/cbc:PenaltyAmount)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PenaltyAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-462]-A UBL invoice should not include the PaymentTerms PaymentTermsDetailsURI',
    )
    def UBL_CR_462(self, ev):
        # not(cac:PaymentTerms/cbc:PaymentTermsDetailsURI)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PaymentTermsDetailsURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-463]-A UBL invoice should not include the PaymentTerms PaymentDueDate',
    )
    def UBL_CR_463(self, ev):
        # not(cac:PaymentTerms/cbc:PaymentDueDate)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:PaymentDueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-464]-A UBL invoice should not include the PaymentTerms InstallmentDueDate',
    )
    def UBL_CR_464(self, ev):
        # not(cac:PaymentTerms/cbc:InstallmentDueDate)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:InstallmentDueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-465]-A UBL invoice should not include the PaymentTerms InvoicingPartyReference',
    )
    def UBL_CR_465(self, ev):
        # not(cac:PaymentTerms/cbc:InvoicingPartyReference)
        return not self._exists(ev, 'cac:PaymentTerms/cbc:InvoicingPartyReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-466]-A UBL invoice should not include the PaymentTerms SettlementPeriod',
    )
    def UBL_CR_466(self, ev):
        # not(cac:PaymentTerms/cac:SettlementPeriod)
        return not self._exists(ev, 'cac:PaymentTerms/cac:SettlementPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-467]-A UBL invoice should not include the PaymentTerms PenaltyPeriod',
    )
    def UBL_CR_467(self, ev):
        # not(cac:PaymentTerms/cac:PenaltyPeriod)
        return not self._exists(ev, 'cac:PaymentTerms/cac:PenaltyPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-468]-A UBL invoice should not include the PaymentTerms ExchangeRate',
    )
    def UBL_CR_468(self, ev):
        # not(cac:PaymentTerms/cac:ExchangeRate)
        return not self._exists(ev, 'cac:PaymentTerms/cac:ExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-469]-A UBL invoice should not include the PaymentTerms ValidityPeriod',
    )
    def UBL_CR_469(self, ev):
        # not(cac:PaymentTerms/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:PaymentTerms/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-470]-A UBL invoice should not include the PrepaidPayment',
    )
    def UBL_CR_470(self, ev):
        # not(cac:PrepaidPayment)
        return not self._exists(ev, 'cac:PrepaidPayment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-471]-A UBL invoice should not include the AllowanceCharge ID',
    )
    def UBL_CR_471(self, ev):
        # not(cac:AllowanceCharge/cbc:ID)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-472]-A UBL invoice should not include the AllowanceCharge PrepaidIndicator',
    )
    def UBL_CR_472(self, ev):
        # not(cac:AllowanceCharge/cbc:PrepaidIndicator)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:PrepaidIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-473]-A UBL invoice should not include the AllowanceCharge SequenceNumeric',
    )
    def UBL_CR_473(self, ev):
        # not(cac:AllowanceCharge/cbc:SequenceNumeric)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:SequenceNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-474]-A UBL invoice should not include the AllowanceCharge AccountingCostCode',
    )
    def UBL_CR_474(self, ev):
        # not(cac:AllowanceCharge/cbc:AccountingCostCode)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:AccountingCostCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-475]-A UBL invoice should not include the AllowanceCharge AccountingCost',
    )
    def UBL_CR_475(self, ev):
        # not(cac:AllowanceCharge/cbc:AccountingCost)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:AccountingCost')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-476]-A UBL invoice should not include the AllowanceCharge PerUnitAmount',
    )
    def UBL_CR_476(self, ev):
        # not(cac:AllowanceCharge/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:AllowanceCharge/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-477]-A UBL invoice should not include the AllowanceCharge TaxCategory Name',
    )
    def UBL_CR_477(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:Name)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-478]-A UBL invoice should not include the AllowanceCharge TaxCategory BaseUnitMeasure',
    )
    def UBL_CR_478(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:BaseUnitMeasure)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:BaseUnitMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-479]-A UBL invoice should not include the AllowanceCharge TaxCategory PerUnitAmount',
    )
    def UBL_CR_479(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-480]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxExemptionReasonCode',
    )
    def UBL_CR_480(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:TaxExemptionReasonCode)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:TaxExemptionReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-481]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxExemptionReason',
    )
    def UBL_CR_481(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:TaxExemptionReason)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:TaxExemptionReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-482]-A UBL invoice should not include the AllowanceCharge TaxCategory TierRange',
    )
    def UBL_CR_482(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:TierRange)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:TierRange')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-483]-A UBL invoice should not include the AllowanceCharge TaxCategory TierRatePercent',
    )
    def UBL_CR_483(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cbc:TierRatePercent)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cbc:TierRatePercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-484]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxScheme Name',
    )
    def UBL_CR_484(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-485]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxScheme TaxTypeCode',
    )
    def UBL_CR_485(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-486]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxScheme CurrencyCode',
    )
    def UBL_CR_486(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-487]-A UBL invoice should not include the AllowanceCharge TaxCategory TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_487(self, ev):
        # not(cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-488]-A UBL invoice should not include the AllowanceCharge TaxTotal',
    )
    def UBL_CR_488(self, ev):
        # not(cac:AllowanceCharge/cac:TaxTotal)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:TaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-489]-A UBL invoice should not include the AllowanceCharge PaymentMeans',
    )
    def UBL_CR_489(self, ev):
        # not(cac:AllowanceCharge/cac:PaymentMeans)
        return not self._exists(ev, 'cac:AllowanceCharge/cac:PaymentMeans')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-490]-A UBL invoice should not include the TaxExchangeRate',
    )
    def UBL_CR_490(self, ev):
        # not(cac:TaxExchangeRate)
        return not self._exists(ev, 'cac:TaxExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-491]-A UBL invoice should not include the PricingExchangeRate',
    )
    def UBL_CR_491(self, ev):
        # not(cac:PricingExchangeRate)
        return not self._exists(ev, 'cac:PricingExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-492]-A UBL invoice should not include the PaymentExchangeRate',
    )
    def UBL_CR_492(self, ev):
        # not(cac:PaymentExchangeRate)
        return not self._exists(ev, 'cac:PaymentExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-493]-A UBL invoice should not include the PaymentAlternativeExchangeRate',
    )
    def UBL_CR_493(self, ev):
        # not(cac:PaymentAlternativeExchangeRate)
        return not self._exists(ev, 'cac:PaymentAlternativeExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-494]-A UBL invoice should not include the TaxTotal RoundingAmount',
    )
    def UBL_CR_494(self, ev):
        # not(cac:TaxTotal/cbc:RoundingAmount)
        return not self._exists(ev, 'cac:TaxTotal/cbc:RoundingAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-495]-A UBL invoice should not include the TaxTotal TaxEvidenceIndicator',
    )
    def UBL_CR_495(self, ev):
        # not(cac:TaxTotal/cbc:TaxEvidenceIndicator)
        return not self._exists(ev, 'cac:TaxTotal/cbc:TaxEvidenceIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-496]-A UBL invoice should not include the TaxTotal TaxIncludedIndicator',
    )
    def UBL_CR_496(self, ev):
        # not(cac:TaxTotal/cbc:TaxIncludedIndicator)
        return not self._exists(ev, 'cac:TaxTotal/cbc:TaxIncludedIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-497]-A UBL invoice should not include the TaxTotal TaxSubtotal CalulationSequenceNumeric',
    )
    def UBL_CR_497(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:CalculationSequenceNumeric)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:CalculationSequenceNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-498]-A UBL invoice should not include the TaxTotal TaxSubtotal TransactionCurrencyTaxAmount',
    )
    def UBL_CR_498(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:TransactionCurrencyTaxAmount)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:TransactionCurrencyTaxAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-499]-A UBL invoice should not include the TaxTotal TaxSubtotal Percent',
    )
    def UBL_CR_499(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:Percent)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:Percent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-500]-A UBL invoice should not include the TaxTotal TaxSubtotal BaseUnitMeasure',
    )
    def UBL_CR_500(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:BaseUnitMeasure)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:BaseUnitMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-501]-A UBL invoice should not include the TaxTotal TaxSubtotal PerUnitAmount',
    )
    def UBL_CR_501(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-502]-A UBL invoice should not include the TaxTotal TaxSubtotal TierRange',
    )
    def UBL_CR_502(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:TierRange)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:TierRange')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-503]-A UBL invoice should not include the TaxTotal TaxSubtotal TierRatePercent',
    )
    def UBL_CR_503(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cbc:TierRatePercent)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cbc:TierRatePercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-504]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory Name',
    )
    def UBL_CR_504(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Name)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-505]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory BaseUnitMeasure',
    )
    def UBL_CR_505(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:BaseUnitMeasure)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:BaseUnitMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-506]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory PerUnitAmount',
    )
    def UBL_CR_506(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-507]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TierRange',
    )
    def UBL_CR_507(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TierRange)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TierRange')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-508]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TierRatePercent',
    )
    def UBL_CR_508(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TierRatePercent)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TierRatePercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-509]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TaxScheme Name',
    )
    def UBL_CR_509(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-510]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TaxScheme TaxTypeCode',
    )
    def UBL_CR_510(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-511]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TaxScheme CurrencyCode',
    )
    def UBL_CR_511(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-512]-A UBL invoice should not include the TaxTotal TaxSubtotal TaxCategory TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_512(self, ev):
        # not(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-513]-A UBL invoice should not include the WithholdingTaxTotal',
    )
    def UBL_CR_513(self, ev):
        # not(cac:WithholdingTaxTotal)
        return not self._exists(ev, 'cac:WithholdingTaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-514]-A UBL invoice should not include the LegalMonetaryTotal PayableAlternativeAmount',
    )
    def UBL_CR_514(self, ev):
        # not(cac:LegalMonetaryTotal/cbc:PayableAlternativeAmount)
        return not self._exists(ev, 'cac:LegalMonetaryTotal/cbc:PayableAlternativeAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-515]-A UBL invoice should not include the InvoiceLine UUID',
    )
    def UBL_CR_515(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cbc:UUID)
        return not self._exists(ev, 'cac:InvoiceLine/cbc:UUID') and not self._exists(ev, 'cac:CreditNoteLine/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-516]-A UBL invoice should not include the InvoiceLine TaxPointDate',
    )
    def UBL_CR_516(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cbc:TaxPointDate)
        return not self._exists(ev, 'cac:InvoiceLine/cbc:TaxPointDate') and not self._exists(ev, 'cac:CreditNoteLine/cbc:TaxPointDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-517]-A UBL invoice should not include the InvoiceLine AccountingCostCode',
    )
    def UBL_CR_517(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cbc:AccountingCostCode)
        return not self._exists(ev, 'cac:InvoiceLine/cbc:AccountingCostCode') and not self._exists(ev, 'cac:CreditNoteLine/cbc:AccountingCostCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-518]-A UBL invoice should not include the InvoiceLine PaymentPurposeCode',
    )
    def UBL_CR_518(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cbc:PaymentPurposeCode)
        return not self._exists(ev, 'cac:InvoiceLine/cbc:PaymentPurposeCode') and not self._exists(ev, 'cac:CreditNoteLine/cbc:PaymentPurposeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-519]-A UBL invoice should not include the InvoiceLine FreeOfChargeIndicator',
    )
    def UBL_CR_519(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cbc:FreeOfChargeIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cbc:FreeOfChargeIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cbc:FreeOfChargeIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-520]-A UBL invoice should not include the InvoiceLine InvoicePeriod StartTime',
    )
    def UBL_CR_520(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:InvoicePeriod/cbc:StartTime)
        return not self._exists(ev, 'cac:InvoiceLine/cac:InvoicePeriod/cbc:StartTime') and not self._exists(ev, 'cac:CreditNoteLine/cac:InvoicePeriod/cbc:StartTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-521]-A UBL invoice should not include the InvoiceLine InvoicePeriod EndTime',
    )
    def UBL_CR_521(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:InvoicePeriod/cbc:EndTime)
        return not self._exists(ev, 'cac:InvoiceLine/cac:InvoicePeriod/cbc:EndTime') and not self._exists(ev, 'cac:CreditNoteLine/cac:InvoicePeriod/cbc:EndTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-522]-A UBL invoice should not include the InvoiceLine InvoicePeriod DurationMeasure',
    )
    def UBL_CR_522(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:InvoicePeriod/cbc:DurationMeasure)
        return not self._exists(ev, 'cac:InvoiceLine/cac:InvoicePeriod/cbc:DurationMeasure') and not self._exists(ev, 'cac:CreditNoteLine/cac:InvoicePeriod/cbc:DurationMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-523]-A UBL invoice should not include the InvoiceLine InvoicePeriod DescriptionCode',
    )
    def UBL_CR_523(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:InvoicePeriod/cbc:DescriptionCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:InvoicePeriod/cbc:DescriptionCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:InvoicePeriod/cbc:DescriptionCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-524]-A UBL invoice should not include the InvoiceLine InvoicePeriod Description',
    )
    def UBL_CR_524(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:InvoicePeriod/cbc:Description)
        return not self._exists(ev, 'cac:InvoiceLine/cac:InvoicePeriod/cbc:Description') and not self._exists(ev, 'cac:CreditNoteLine/cac:InvoicePeriod/cbc:Description')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-525]-A UBL invoice should not include the InvoiceLine OrderLineReference SalesOrderLineID',
    )
    def UBL_CR_525(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:OrderLineReference/cbc:SalesOrderLineID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:OrderLineReference/cbc:SalesOrderLineID') and not self._exists(ev, 'cac:CreditNoteLine/cac:OrderLineReference/cbc:SalesOrderLineID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-526]-A UBL invoice should not include the InvoiceLine OrderLineReference UUID',
    )
    def UBL_CR_526(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:OrderLineReference/cbc:UUID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:OrderLineReference/cbc:UUID') and not self._exists(ev, 'cac:CreditNoteLine/cac:OrderLineReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-527]-A UBL invoice should not include the InvoiceLine OrderLineReference LineStatusCode',
    )
    def UBL_CR_527(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:OrderLineReference/cbc:LineStatusCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:OrderLineReference/cbc:LineStatusCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:OrderLineReference/cbc:LineStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-528]-A UBL invoice should not include the InvoiceLine OrderLineReference OrderReference',
    )
    def UBL_CR_528(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:OrderLineReference/cac:OrderReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:OrderLineReference/cac:OrderReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:OrderLineReference/cac:OrderReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-529]-A UBL invoice should not include the InvoiceLine DespatchLineReference',
    )
    def UBL_CR_529(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DespatchLineReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DespatchLineReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:DespatchLineReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-530]-A UBL invoice should not include the InvoiceLine ReceiptLineReference',
    )
    def UBL_CR_530(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:ReceiptLineReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:ReceiptLineReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:ReceiptLineReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-531]-A UBL invoice should not include the InvoiceLine BillingReference',
    )
    def UBL_CR_531(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:BillingReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:BillingReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:BillingReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-532]-A UBL invoice should not include the InvoiceLine DocumentReference CopyIndicator',
    )
    def UBL_CR_532(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:CopyIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:CopyIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:CopyIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-533]-A UBL invoice should not include the InvoiceLine DocumentReference UUID',
    )
    def UBL_CR_533(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:UUID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:UUID') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:UUID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-534]-A UBL invoice should not include the InvoiceLine DocumentReference IssueDate',
    )
    def UBL_CR_534(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:IssueDate)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:IssueDate') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:IssueDate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-535]-A UBL invoice should not include the InvoiceLine DocumentReference IssueTime',
    )
    def UBL_CR_535(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:IssueTime)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:IssueTime') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:IssueTime')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-537]-A UBL invoice should not include the InvoiceLine DocumentReference DocumentType',
    )
    def UBL_CR_537(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:DocumentType)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:DocumentType') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:DocumentType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-538]-A UBL invoice should not include the InvoiceLine DocumentReference Xpath',
    )
    def UBL_CR_538(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:XPath)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:XPath') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:XPath')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-539]-A UBL invoice should not include the InvoiceLine DocumentReference LanguageID',
    )
    def UBL_CR_539(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:LanguageID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:LanguageID') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:LanguageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-540]-A UBL invoice should not include the InvoiceLine DocumentReference LocaleCode',
    )
    def UBL_CR_540(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:LocaleCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:LocaleCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:LocaleCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-541]-A UBL invoice should not include the InvoiceLine DocumentReference VersionID',
    )
    def UBL_CR_541(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:VersionID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:VersionID') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:VersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-542]-A UBL invoice should not include the InvoiceLine DocumentReference DocumentStatusCode',
    )
    def UBL_CR_542(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:DocumentStatusCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:DocumentStatusCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:DocumentStatusCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-543]-A UBL invoice should not include the InvoiceLine DocumentReference DocumentDescription',
    )
    def UBL_CR_543(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cbc:DocumentDescription)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cbc:DocumentDescription') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cbc:DocumentDescription')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-544]-A UBL invoice should not include the InvoiceLine DocumentReference Attachment',
    )
    def UBL_CR_544(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cac:Attachment)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cac:Attachment') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cac:Attachment')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-545]-A UBL invoice should not include the InvoiceLine DocumentReference ValidityPeriod',
    )
    def UBL_CR_545(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cac:ValidityPeriod)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cac:ValidityPeriod') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cac:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-546]-A UBL invoice should not include the InvoiceLine DocumentReference IssuerParty',
    )
    def UBL_CR_546(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cac:IssuerParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cac:IssuerParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-547]-A UBL invoice should not include the InvoiceLine DocumentReference ResultOfVerification',
    )
    def UBL_CR_547(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DocumentReference/cac:ResultOfVerification)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DocumentReference/cac:ResultOfVerification') and not self._exists(ev, 'cac:CreditNoteLine/cac:DocumentReference/cac:ResultOfVerification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-548]-A UBL invoice should not include the InvoiceLine PricingReference',
    )
    def UBL_CR_548(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:PricingReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:PricingReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:PricingReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-549]-A UBL invoice should not include the InvoiceLine OriginatorParty',
    )
    def UBL_CR_549(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:OriginatorParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:OriginatorParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:OriginatorParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-550]-A UBL invoice should not include the InvoiceLine Delivery',
    )
    def UBL_CR_550(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Delivery)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Delivery') and not self._exists(ev, 'cac:CreditNoteLine/cac:Delivery')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-551]-A UBL invoice should not include the InvoiceLine PaymentTerms',
    )
    def UBL_CR_551(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:PaymentTerms)
        return not self._exists(ev, 'cac:InvoiceLine/cac:PaymentTerms') and not self._exists(ev, 'cac:CreditNoteLine/cac:PaymentTerms')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-552]-A UBL invoice should not include the InvoiceLine AllowanceCharge ID',
    )
    def UBL_CR_552(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:ID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:ID') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-553]-A UBL invoice should not include the InvoiceLine AllowanceCharge PrepaidIndicator',
    )
    def UBL_CR_553(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:PrepaidIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:PrepaidIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:PrepaidIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-554]-A UBL invoice should not include the InvoiceLine AllowanceCharge SequenceNumeric',
    )
    def UBL_CR_554(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:SequenceNumeric)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:SequenceNumeric') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:SequenceNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-555]-A UBL invoice should not include the InvoiceLine AllowanceCharge AccountingCostCode',
    )
    def UBL_CR_555(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:AccountingCostCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:AccountingCostCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:AccountingCostCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-556]-A UBL invoice should not include the InvoiceLine AllowanceCharge AccountingCost',
    )
    def UBL_CR_556(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:AccountingCost)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:AccountingCost') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:AccountingCost')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-557]-A UBL invoice should not include the InvoiceLine AllowanceCharge PerUnitAmount',
    )
    def UBL_CR_557(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cbc:PerUnitAmount') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-558]-A UBL invoice should not include the InvoiceLine AllowanceCharge TaxCategory',
    )
    def UBL_CR_558(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cac:TaxCategory)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cac:TaxCategory') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cac:TaxCategory')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-559]-A UBL invoice should not include the InvoiceLine AllowanceCharge TaxTotal',
    )
    def UBL_CR_559(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cac:TaxTotal)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cac:TaxTotal') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cac:TaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-560]-A UBL invoice should not include the InvoiceLine AllowanceCharge PaymentMeans',
    )
    def UBL_CR_560(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:AllowanceCharge/cac:PaymentMeans)
        return not self._exists(ev, 'cac:InvoiceLine/cac:AllowanceCharge/cac:PaymentMeans') and not self._exists(ev, 'cac:CreditNoteLine/cac:AllowanceCharge/cac:PaymentMeans')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-561]-A UBL invoice should not include the InvoiceLine TaxTotal',
    )
    def UBL_CR_561(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:TaxTotal)
        return not self._exists(ev, 'cac:InvoiceLine/cac:TaxTotal') and not self._exists(ev, 'cac:CreditNoteLine/cac:TaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-562]-A UBL invoice should not include the InvoiceLine WithholdingTaxTotal',
    )
    def UBL_CR_562(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:WithholdingTaxTotal)
        return not self._exists(ev, 'cac:InvoiceLine/cac:WithholdingTaxTotal') and not self._exists(ev, 'cac:CreditNoteLine/cac:WithholdingTaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-563]-A UBL invoice should not include the InvoiceLine Item PackQuantity',
    )
    def UBL_CR_563(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:PackQuantity)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:PackQuantity') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:PackQuantity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-564]-A UBL invoice should not include the InvoiceLine Item PackSizeNumeric',
    )
    def UBL_CR_564(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:PackSizeNumeric)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:PackSizeNumeric') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:PackSizeNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-565]-A UBL invoice should not include the InvoiceLine Item CatalogueIndicator',
    )
    def UBL_CR_565(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:CatalogueIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:CatalogueIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:CatalogueIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-566]-A UBL invoice should not include the InvoiceLine Item HazardousRiskIndicator',
    )
    def UBL_CR_566(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:HazardousRiskIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:HazardousRiskIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:HazardousRiskIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-567]-A UBL invoice should not include the InvoiceLine Item AdditionalInformation',
    )
    def UBL_CR_567(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:AdditionalInformation)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:AdditionalInformation') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:AdditionalInformation')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-568]-A UBL invoice should not include the InvoiceLine Item Keyword',
    )
    def UBL_CR_568(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:Keyword)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:Keyword') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:Keyword')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-569]-A UBL invoice should not include the InvoiceLine Item BrandName',
    )
    def UBL_CR_569(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:BrandName)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:BrandName') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:BrandName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-570]-A UBL invoice should not include the InvoiceLine Item ModelName',
    )
    def UBL_CR_570(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cbc:ModelName)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cbc:ModelName') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cbc:ModelName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-571]-A UBL invoice should not include the InvoiceLine Item BuyersItemIdentification ExtendedID',
    )
    def UBL_CR_571(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:BuyersItemIdentification/cbc:ExtendedID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:BuyersItemIdentification/cbc:ExtendedID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:BuyersItemIdentification/cbc:ExtendedID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-572]-A UBL invoice should not include the InvoiceLine Item BuyersItemIdentification BarcodeSymbologyID',
    )
    def UBL_CR_572(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:BuyersItemIdentification/cbc:BarcodeSymbologyID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:BuyersItemIdentification/cbc:BarcodeSymbologyID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:BuyersItemIdentification/cbc:BarcodeSymbologyID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-573]-A UBL invoice should not include the InvoiceLine Item BuyersItemIdentification PhysicalAttribute',
    )
    def UBL_CR_573(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:BuyersItemIdentification/cac:PhysicalAttribute)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:BuyersItemIdentification/cac:PhysicalAttribute') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:BuyersItemIdentification/cac:PhysicalAttribute')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-574]-A UBL invoice should not include the InvoiceLine Item BuyersItemIdentification MeasurementDimension',
    )
    def UBL_CR_574(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:BuyersItemIdentification/cac:MeasurementDimension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:BuyersItemIdentification/cac:MeasurementDimension') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:BuyersItemIdentification/cac:MeasurementDimension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-575]-A UBL invoice should not include the InvoiceLine Item BuyersItemIdentification IssuerParty',
    )
    def UBL_CR_575(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:BuyersItemIdentification/cac:IssuerParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:BuyersItemIdentification/cac:IssuerParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:BuyersItemIdentification/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-576]-A UBL invoice should not include the InvoiceLine Item SellersItemIdentification ExtendedID',
    )
    def UBL_CR_576(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:SellersItemIdentification/cbc:ExtendedID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cbc:ExtendedID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:SellersItemIdentification/cbc:ExtendedID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-577]-A UBL invoice should not include the InvoiceLine Item SellersItemIdentification BarcodeSymbologyID',
    )
    def UBL_CR_577(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:SellersItemIdentification/cbc:BarcodeSymbologyID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cbc:BarcodeSymbologyID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:SellersItemIdentification/cbc:BarcodeSymbologyID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-578]-A UBL invoice should not include the InvoiceLine Item SellersItemIdentification PhysicalAttribute',
    )
    def UBL_CR_578(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:SellersItemIdentification/cac:PhysicalAttribute)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cac:PhysicalAttribute') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:SellersItemIdentification/cac:PhysicalAttribute')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-579]-A UBL invoice should not include the InvoiceLine Item SellersItemIdentification MeasurementDimension',
    )
    def UBL_CR_579(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:SellersItemIdentification/cac:MeasurementDimension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cac:MeasurementDimension') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:SellersItemIdentification/cac:MeasurementDimension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-580]-A UBL invoice should not include the InvoiceLine Item SellersItemIdentification IssuerParty',
    )
    def UBL_CR_580(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:SellersItemIdentification/cac:IssuerParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cac:IssuerParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:SellersItemIdentification/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-581]-A UBL invoice should not include the InvoiceLine Item ManufacturersItemIdentification',
    )
    def UBL_CR_581(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ManufacturersItemIdentification)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ManufacturersItemIdentification') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ManufacturersItemIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-582]-A UBL invoice should not include the InvoiceLine Item StandardItemIdentification ExtendedID',
    )
    def UBL_CR_582(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:StandardItemIdentification/cbc:ExtendedID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cbc:ExtendedID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cbc:ExtendedID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-583]-A UBL invoice should not include the InvoiceLine Item StandardItemIdentification BarcodeSymbologyID',
    )
    def UBL_CR_583(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:StandardItemIdentification/cbc:BarcodeSymbologyID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cbc:BarcodeSymbologyID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cbc:BarcodeSymbologyID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-584]-A UBL invoice should not include the InvoiceLine Item StandardItemIdentification PhysicalAttribute',
    )
    def UBL_CR_584(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:StandardItemIdentification/cac:PhysicalAttribute)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cac:PhysicalAttribute') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cac:PhysicalAttribute')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-585]-A UBL invoice should not include the InvoiceLine Item StandardItemIdentification MeasurementDimension',
    )
    def UBL_CR_585(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:StandardItemIdentification/cac:MeasurementDimension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cac:MeasurementDimension') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cac:MeasurementDimension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-586]-A UBL invoice should not include the InvoiceLine Item StandardItemIdentification IssuerParty',
    )
    def UBL_CR_586(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:StandardItemIdentification/cac:IssuerParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:StandardItemIdentification/cac:IssuerParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:StandardItemIdentification/cac:IssuerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-587]-A UBL invoice should not include the InvoiceLine Item CatalogueItemIdentification',
    )
    def UBL_CR_587(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:CatalogueItemIdentification)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:CatalogueItemIdentification') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:CatalogueItemIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-588]-A UBL invoice should not include the InvoiceLine Item AdditionalItemIdentification',
    )
    def UBL_CR_588(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemIdentification)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemIdentification') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemIdentification')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-589]-A UBL invoice should not include the InvoiceLine Item CatalogueDocumentReference',
    )
    def UBL_CR_589(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:CatalogueDocumentReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:CatalogueDocumentReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:CatalogueDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-590]-A UBL invoice should not include the InvoiceLine Item ItemSpecificationDocumentReference',
    )
    def UBL_CR_590(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ItemSpecificationDocumentReference)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ItemSpecificationDocumentReference') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ItemSpecificationDocumentReference')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-591]-A UBL invoice should not include the InvoiceLine Item OriginCountry Name',
    )
    def UBL_CR_591(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:OriginCountry/cbc:Name)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:OriginCountry/cbc:Name') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:OriginCountry/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-592]-A UBL invoice should not include the InvoiceLine Item CommodityClassification NatureCode',
    )
    def UBL_CR_592(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:CommodityClassification/cbc:NatureCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:NatureCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:CommodityClassification/cbc:NatureCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-593]-A UBL invoice should not include the InvoiceLine Item CommodityClassification CargoTypeCode',
    )
    def UBL_CR_593(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:CommodityClassification/cbc:CargoTypeCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:CargoTypeCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:CommodityClassification/cbc:CargoTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-594]-A UBL invoice should not include the InvoiceLine Item CommodityClassification CommodityCode',
    )
    def UBL_CR_594(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:CommodityClassification/cbc:CommodityCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:CommodityClassification/cbc:CommodityCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:CommodityClassification/cbc:CommodityCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-595]-A UBL invoice should not include the InvoiceLine Item TransactionConditions',
    )
    def UBL_CR_595(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:TransactionConditions)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:TransactionConditions') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:TransactionConditions')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-596]-A UBL invoice should not include the InvoiceLine Item HazardousItem',
    )
    def UBL_CR_596(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:HazardousItem)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:HazardousItem') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:HazardousItem')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-597]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory Name',
    )
    def UBL_CR_597(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:Name)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:Name') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-598]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory BaseUnitMeasure',
    )
    def UBL_CR_598(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:BaseUnitMeasure)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:BaseUnitMeasure') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:BaseUnitMeasure')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-599]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory PerUnitAmount',
    )
    def UBL_CR_599(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:PerUnitAmount') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-600]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxExemptionReasonCode',
    )
    def UBL_CR_600(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReasonCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReasonCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-601]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxExemptionReason',
    )
    def UBL_CR_601(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReason)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReason') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TaxExemptionReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-602]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TierRange',
    )
    def UBL_CR_602(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRange)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRange') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRange')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-603]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TierRatePercent',
    )
    def UBL_CR_603(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRatePercent)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRatePercent') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cbc:TierRatePercent')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-604]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxScheme Name',
    )
    def UBL_CR_604(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:Name)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:Name') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:Name')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-605]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxScheme TaxTypeCode',
    )
    def UBL_CR_605(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:TaxTypeCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:TaxTypeCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:TaxTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-606]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxScheme CurrencyCode',
    )
    def UBL_CR_606(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:CurrencyCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:CurrencyCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cbc:CurrencyCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-607]-A UBL invoice should not include the InvoiceLine Item ClassifiedTaxCategory TaxScheme JurisdictionRegionAddress',
    )
    def UBL_CR_607(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ClassifiedTaxCategory/cac:TaxScheme/cac:JurisdictionRegionAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-608]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ID',
    )
    def UBL_CR_608(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:ID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-609]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty NameCode',
    )
    def UBL_CR_609(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:NameCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:NameCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:NameCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-610]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty TestMethod',
    )
    def UBL_CR_610(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:TestMethod)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:TestMethod') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:TestMethod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-611]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ValueQuantity',
    )
    def UBL_CR_611(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:ValueQuantity)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQuantity') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQuantity')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-612]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ValueQualifier',
    )
    def UBL_CR_612(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:ValueQualifier)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQualifier') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQualifier')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-613]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ImportanceCode',
    )
    def UBL_CR_613(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:ImportanceCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ImportanceCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:ImportanceCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-614]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ListValue',
    )
    def UBL_CR_614(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cbc:ListValue)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ListValue') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cbc:ListValue')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-615]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty UsabilityPeriod',
    )
    def UBL_CR_615(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cac:UsabilityPeriod)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cac:UsabilityPeriod') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cac:UsabilityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-616]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ItemPropertyGroup',
    )
    def UBL_CR_616(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyGroup)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyGroup') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyGroup')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-617]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty RangeDimension',
    )
    def UBL_CR_617(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cac:RangeDimension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cac:RangeDimension') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cac:RangeDimension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-618]-A UBL invoice should not include the InvoiceLine Item AdditionalItemProperty ItemPropertyRange',
    )
    def UBL_CR_618(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyRange)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyRange') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:AdditionalItemProperty/cac:ItemPropertyRange')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-619]-A UBL invoice should not include the InvoiceLine Item ManufacturerParty',
    )
    def UBL_CR_619(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ManufacturerParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ManufacturerParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ManufacturerParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-620]-A UBL invoice should not include the InvoiceLine Item InformationContentProviderParty',
    )
    def UBL_CR_620(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:InformationContentProviderParty)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:InformationContentProviderParty') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:InformationContentProviderParty')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-621]-A UBL invoice should not include the InvoiceLine Item OriginAddress',
    )
    def UBL_CR_621(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:OriginAddress)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:OriginAddress') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:OriginAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-622]-A UBL invoice should not include the InvoiceLine Item ItemInstance',
    )
    def UBL_CR_622(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:ItemInstance)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:ItemInstance') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:ItemInstance')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-623]-A UBL invoice should not include the InvoiceLine Item Certificate',
    )
    def UBL_CR_623(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:Certificate)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:Certificate') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:Certificate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-624]-A UBL invoice should not include the InvoiceLine Item Dimension',
    )
    def UBL_CR_624(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Item/cac:Dimension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Item/cac:Dimension') and not self._exists(ev, 'cac:CreditNoteLine/cac:Item/cac:Dimension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-625]-A UBL invoice should not include the InvoiceLine Item Price PriceChangeReason',
    )
    def UBL_CR_625(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:PriceChangeReason)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:PriceChangeReason') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:PriceChangeReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-626]-A UBL invoice should not include the InvoiceLine Item Price PriceTypeCode',
    )
    def UBL_CR_626(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:PriceTypeCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:PriceTypeCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:PriceTypeCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-627]-A UBL invoice should not include the InvoiceLine Item Price PriceType',
    )
    def UBL_CR_627(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:PriceType)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:PriceType') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:PriceType')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-628]-A UBL invoice should not include the InvoiceLine Item Price OrderableUnitFactorRate',
    )
    def UBL_CR_628(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:OrderableUnitFactorRate)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:OrderableUnitFactorRate') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:OrderableUnitFactorRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-629]-A UBL invoice should not include the InvoiceLine Item Price ValidityPeriod',
    )
    def UBL_CR_629(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:ValidityPeriod)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:ValidityPeriod') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:ValidityPeriod')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-630]-A UBL invoice should not include the InvoiceLine Item Price PriceList',
    )
    def UBL_CR_630(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cbc:PriceList)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cbc:PriceList') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cbc:PriceList')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-632]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge ID',
    )
    def UBL_CR_632(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:ID)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:ID') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:ID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-633]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge AllowanceChargeReasonCode',
    )
    def UBL_CR_633(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-634]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge AllowanceChargeReason',
    )
    def UBL_CR_634(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReason)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReason') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-635]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge MultiplierFactorNumeric',
    )
    def UBL_CR_635(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:MultiplierFactorNumeric)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:MultiplierFactorNumeric') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:MultiplierFactorNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-636]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge PrepaidIndicator',
    )
    def UBL_CR_636(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:PrepaidIndicator)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:PrepaidIndicator') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:PrepaidIndicator')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-637]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge SequenceNumeric',
    )
    def UBL_CR_637(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:SequenceNumeric)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:SequenceNumeric') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:SequenceNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-638]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge AccountingCostCode',
    )
    def UBL_CR_638(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:AccountingCostCode)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:AccountingCostCode') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:AccountingCostCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-639]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge AccountingCost',
    )
    def UBL_CR_639(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:AccountingCost)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:AccountingCost') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:AccountingCost')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-640]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge PerUnitAmount',
    )
    def UBL_CR_640(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cbc:PerUnitAmount)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cbc:PerUnitAmount') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cbc:PerUnitAmount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-641]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge TaxCategory',
    )
    def UBL_CR_641(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cac:TaxCategory)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cac:TaxCategory') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cac:TaxCategory')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-642]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge TaxTotal',
    )
    def UBL_CR_642(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cac:TaxTotal)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cac:TaxTotal') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cac:TaxTotal')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-643]-A UBL invoice should not include the InvoiceLine Item Price AllowanceCharge PaymentMeans',
    )
    def UBL_CR_643(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:AllowanceCharge/cac:PaymentMeans)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:AllowanceCharge/cac:PaymentMeans') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:AllowanceCharge/cac:PaymentMeans')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-644]-A UBL invoice should not include the InvoiceLine Item Price PricingExchangeRate',
    )
    def UBL_CR_644(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:Price/cac:PricingExchangeRate)
        return not self._exists(ev, 'cac:InvoiceLine/cac:Price/cac:PricingExchangeRate') and not self._exists(ev, 'cac:CreditNoteLine/cac:Price/cac:PricingExchangeRate')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-645]-A UBL invoice should not include the InvoiceLine DeliveryTerms',
    )
    def UBL_CR_645(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:DeliveryTerms)
        return not self._exists(ev, 'cac:InvoiceLine/cac:DeliveryTerms') and not self._exists(ev, 'cac:CreditNoteLine/cac:DeliveryTerms')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-646]-A UBL invoice should not include the InvoiceLine SubInvoiceLine',
    )
    def UBL_CR_646(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:SubInvoiceLine)
        return not self._exists(ev, 'cac:InvoiceLine/cac:SubInvoiceLine') and not self._exists(ev, 'cac:CreditNoteLine/cac:SubInvoiceLine')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-647]-A UBL invoice should not include the InvoiceLine ItemPriceExtension',
    )
    def UBL_CR_647(self, ev):
        # not((cac:InvoiceLine|cac:CreditNoteLine)/cac:ItemPriceExtension)
        return not self._exists(ev, 'cac:InvoiceLine/cac:ItemPriceExtension') and not self._exists(ev, 'cac:CreditNoteLine/cac:ItemPriceExtension')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-648]-A UBL invoice should not include the CustomizationID scheme identifier',
    )
    def UBL_CR_648(self, ev):
        # not(cbc:CustomizationID/@schemeID)
        return not self._exists(ev, 'cbc:CustomizationID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-649]-A UBL invoice should not include the ProfileID scheme identifier',
    )
    def UBL_CR_649(self, ev):
        # not(cbc:ProfileID/@schemeID)
        return not self._exists(ev, 'cbc:ProfileID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-650]-A UBL invoice shall not include the Invoice ID scheme identifier',
    )
    def UBL_CR_650(self, ev):
        # not(cbc:ID/@schemeID)
        return not self._exists(ev, 'cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-651]-A UBL invoice should not include the SalesOrderID scheme identifier',
    )
    def UBL_CR_651(self, ev):
        # not(cbc:SalesOrderID/@schemeID)
        return not self._exists(ev, 'cbc:SalesOrderID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-652]-A UBL invoice should not include the PartyTaxScheme CompanyID scheme identifier',
    )
    def UBL_CR_652(self, ev):
        # not(//cac:PartyTaxScheme/cbc:CompanyID/@schemeID)
        return not self._exists(ev, '//cac:PartyTaxScheme/cbc:CompanyID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-653]-A UBL invoice should not include the PaymentID scheme identifier',
    )
    def UBL_CR_653(self, ev):
        # not(cac:PaymentMeans/cbc:PaymentID/@schemeID)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:PaymentID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-654]-A UBL invoice should not include the PayeeFinancialAccount scheme identifier',
    )
    def UBL_CR_654(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID/@schemeID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-655]-A UBL invoice shall not include the FinancialInstitutionBranch ID scheme identifier',
    )
    def UBL_CR_655(self, ev):
        # not(cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID/@schemeID)
        return not self._exists(ev, 'cac:PaymentMeans/cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-656]-A UBL invoice should not include the InvoiceTypeCode listID',
    )
    def UBL_CR_656(self, ev):
        # not(cbc:InvoiceTypeCode/@listID)
        return not self._exists(ev, 'cbc:InvoiceTypeCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-657]-A UBL invoice should not include the DocumentCurrencyCode listID',
    )
    def UBL_CR_657(self, ev):
        # not(cbc:DocumentCurrencyCode/@listID)
        return not self._exists(ev, 'cbc:DocumentCurrencyCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-658]-A UBL invoice should not include the TaxCurrencyCode listID',
    )
    def UBL_CR_658(self, ev):
        # not(cbc:TaxCurrencyCode/@listID)
        return not self._exists(ev, 'cbc:TaxCurrencyCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-659]-A UBL invoice shall not include the AdditionalDocumentReference DocumentTypeCode listID',
    )
    def UBL_CR_659(self, ev):
        # not(cac:AdditionalDocumentReference/cbc:DocumentTypeCode/@listID)
        return not self._exists(ev, 'cac:AdditionalDocumentReference/cbc:DocumentTypeCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-660]-A UBL invoice should not include the Country Identification code listID',
    )
    def UBL_CR_660(self, ev):
        # not(//cac:Country/cbc:IdentificationCode/@listID)
        return not self._exists(ev, '//cac:Country/cbc:IdentificationCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-661]-A UBL invoice should not include the PaymentMeansCode listID',
    )
    def UBL_CR_661(self, ev):
        # not(cac:PaymentMeans/cbc:PaymentMeansCode/@listID)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:PaymentMeansCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-662]-A UBL invoice should not include the AllowanceChargeReasonCode listID',
    )
    def UBL_CR_662(self, ev):
        # not(//cbc:AllowanceChargeReasonCode/@listID)
        return not self._exists(ev, '//cbc:AllowanceChargeReasonCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-663]-A UBL invoice should not include the unitCodeListID',
    )
    def UBL_CR_663(self, ev):
        # not(//@unitCodeListID)
        return not self._exists(ev, '//@unitCodeListID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-664]-A UBL invoice should not include the FinancialInstitutionBranch FinancialInstitution',
    )
    def UBL_CR_664(self, ev):
        # not(//cac:FinancialInstitution)
        return not self._exists(ev, '//cac:FinancialInstitution')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message="[UBL-CR-665]-A UBL invoice should not include the AdditionalDocumentReference ID schemeID unless the DocumentTypeCode equals '130'",
    )
    def UBL_CR_665(self, ev):
        return not ev.present(_ADDITIONAL_DOCUMENT_REFERENCE) or ev.xpath(ev.node, "not(//cac:AdditionalDocumentReference[cbc:DocumentTypeCode != '130' or not(cbc:DocumentTypeCode)]/cbc:ID/@schemeID)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-CR-666]-A UBL invoice shall not include an AdditionalDocumentReference simultaneously referring an Invoice Object Identifier and an Attachment',
    )
    def UBL_CR_666(self, ev):
        return not ev.present(_ADDITIONAL_DOCUMENT_REFERENCE) or ev.xpath(ev.node, "not(//cac:AdditionalDocumentReference[cbc:DocumentTypeCode = '130']/cac:Attachment)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-667]-A UBL invoice should not include a Buyer Item Identification schemeID',
    )
    def UBL_CR_667(self, ev):
        # not(//cac:BuyersItemIdentification/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:BuyersItemIdentification/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-668]-A UBL invoice should not include a Sellers Item Identification schemeID',
    )
    def UBL_CR_668(self, ev):
        # not(//cac:SellersItemIdentification/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:SellersItemIdentification/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-669]-A UBL invoice should not include a Price Allowance Reason Code',
    )
    def UBL_CR_669(self, ev):
        # not(//cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode)
        return not self._exists(ev, '//cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReasonCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-670]-A UBL invoice should not include a Price Allowance Reason',
    )
    def UBL_CR_670(self, ev):
        # not(//cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReason)
        return not self._exists(ev, '//cac:Price/cac:AllowanceCharge/cbc:AllowanceChargeReason')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-671]-A UBL invoice should not include a Price Allowance Multiplier Factor',
    )
    def UBL_CR_671(self, ev):
        # not(//cac:Price/cac:AllowanceCharge/cbc:MultiplierFactorNumeric)
        return not self._exists(ev, '//cac:Price/cac:AllowanceCharge/cbc:MultiplierFactorNumeric')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-672]-A UBL credit note should not include the CreditNoteTypeCode listID',
    )
    def UBL_CR_672(self, ev):
        # not(cbc:CreditNoteTypeCode/@listID)
        return not self._exists(ev, 'cbc:CreditNoteTypeCode/@listID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-CR-673]-A UBL invoice shall not include an AdditionalDocumentReference simultaneously referring an Invoice Object Identifier and an Document Description',
    )
    def UBL_CR_673(self, ev):
        return not ev.present(_ADDITIONAL_DOCUMENT_REFERENCE) or ev.xpath(ev.node, "not(//cac:AdditionalDocumentReference[cbc:DocumentTypeCode = '130']/cbc:DocumentDescription)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-674]-A UBL invoice should not include the PrimaryAccountNumber schemeID',
    )
    def UBL_CR_674(self, ev):
        # not(//cbc:PrimaryAccountNumberID/@schemeID)
        return not self._exists(ev, '//cbc:PrimaryAccountNumberID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-675]-A UBL invoice should not include the NetworkID schemeID',
    )
    def UBL_CR_675(self, ev):
        # not(//cac:CardAccount/cbc:NetworkID/@schemeID)
        return not self._exists(ev, '//cac:CardAccount/cbc:NetworkID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-676]-A UBL invoice should not include the PaymentMandate/ID schemeID',
    )
    def UBL_CR_676(self, ev):
        # not(//cac:PaymentMandate/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:PaymentMandate/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-677]-A UBL invoice should not include the PayerFinancialAccount/ID schemeID',
    )
    def UBL_CR_677(self, ev):
        # not(//cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-678]-A UBL invoice should not include the TaxCategory/ID schemeID',
    )
    def UBL_CR_678(self, ev):
        # not(//cac:TaxCategory/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:TaxCategory/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-679]-A UBL invoice should not include the ClassifiedTaxCategory/ID schemeID',
    )
    def UBL_CR_679(self, ev):
        # not(//cac:ClassifiedTaxCategory/cbc:ID/@schemeID)
        return not self._exists(ev, '//cac:ClassifiedTaxCategory/cbc:ID/@schemeID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-680]-A UBL invoice should not include the PaymentMeans/PayerFinancialAccount',
    )
    def UBL_CR_680(self, ev):
        # not(//cac:PaymentMeans/cac:PayerFinancialAccount)
        return not self._exists(ev, '//cac:PaymentMeans/cac:PayerFinancialAccount')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-681]-A UBL invoice should not include the PaymentMeans InstructionNote',
    )
    def UBL_CR_681(self, ev):
        # not(cac:PaymentMeans/cbc:InstructionNote)
        return not self._exists(ev, 'cac:PaymentMeans/cbc:InstructionNote')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-CR-682]-A UBL invoice should not include the Delivery DeliveryAddress',
    )
    def UBL_CR_682(self, ev):
        # not(cac:Delivery/cac:DeliveryAddress)
        return not self._exists(ev, 'cac:Delivery/cac:DeliveryAddress')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-08]-Scheme name attribute should not be present',
    )
    def UBL_DT_08(self, ev):
        # not(//@schemeName)
        return not self._exists(ev, '//@schemeName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-09]-Scheme agency name attribute should not be present',
    )
    def UBL_DT_09(self, ev):
        # not(//@schemeAgencyName)
        return not self._exists(ev, '//@schemeAgencyName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-10]-Scheme data uri attribute should not be present',
    )
    def UBL_DT_10(self, ev):
        # not(//@schemeDataURI)
        return not self._exists(ev, '//@schemeDataURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-11]-Scheme uri attribute should not be present',
    )
    def UBL_DT_11(self, ev):
        # not(//@schemeURI)
        return not self._exists(ev, '//@schemeURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-12]-Format attribute should not be present',
    )
    def UBL_DT_12(self, ev):
        # not(//@format)
        return not self._exists(ev, '//@format')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-13]-Unit code list identifier attribute should not be present',
    )
    def UBL_DT_13(self, ev):
        # not(//@unitCodeListIdentifier)
        return not self._exists(ev, '//@unitCodeListIdentifier')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-14]-Unit code list agency identifier attribute should not be present',
    )
    def UBL_DT_14(self, ev):
        # not(//@unitCodeListAgencyIdentifier)
        return not self._exists(ev, '//@unitCodeListAgencyIdentifier')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-15]-Unit code list agency name attribute should not be present',
    )
    def UBL_DT_15(self, ev):
        # not(//@unitCodeListAgencyName)
        return not self._exists(ev, '//@unitCodeListAgencyName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-16]-List agency name attribute should not be present',
    )
    def UBL_DT_16(self, ev):
        # not(//@listAgencyName)
        return not self._exists(ev, '//@listAgencyName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-17]-List name attribute should not be present',
    )
    def UBL_DT_17(self, ev):
        # not(//@listName)
        return not self._exists(ev, '//@listName')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-18]-Name attribute should not be present',
    )
    def UBL_DT_18(self, ev):
        return not ev.present_attribute('name') or ev.xpath(ev.node, 'count(//@name) - count(//cbc:PaymentMeansCode/@name) <= 0')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-19]-Language identifier attribute should not be present',
    )
    def UBL_DT_19(self, ev):
        # not(//@languageID)
        return not self._exists(ev, '//@languageID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-20]-List uri attribute should not be present',
    )
    def UBL_DT_20(self, ev):
        # not(//@listURI)
        return not self._exists(ev, '//@listURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-21]-List scheme uri attribute should not be present',
    )
    def UBL_DT_21(self, ev):
        # not(//@listSchemeURI)
        return not self._exists(ev, '//@listSchemeURI')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-22]-Language local identifier attribute should not be present',
    )
    def UBL_DT_22(self, ev):
        # not(//@languageLocaleID)
        return not self._exists(ev, '//@languageLocaleID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-23]-Uri attribute should not be present',
    )
    def UBL_DT_23(self, ev):
        # not(//@uri)
        return not self._exists(ev, '//@uri')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-24]-Currency code list version id should not be present',
    )
    def UBL_DT_24(self, ev):
        # not(//@currencyCodeListVersionID)
        return not self._exists(ev, '//@currencyCodeListVersionID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-25]-CharacterSetCode attribute should not be present',
    )
    def UBL_DT_25(self, ev):
        # not(//@characterSetCode)
        return not self._exists(ev, '//@characterSetCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING, message='[UBL-DT-26]-EncodingCode attribute should not be present',
    )
    def UBL_DT_26(self, ev):
        # not(//@encodingCode)
        return not self._exists(ev, '//@encodingCode')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-27]-Scheme Agency ID attribute should not be present',
    )
    def UBL_DT_27(self, ev):
        # not(//@schemeAgencyID)
        return not self._exists(ev, '//@schemeAgencyID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, flag=WARNING,
        message='[UBL-DT-28]-List Agency ID attribute should not be present',
    )
    def UBL_DT_28(self, ev):
        # not(//@listAgencyID)
        return not self._exists(ev, '//@listAgencyID')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-01]-Contract identifier shall occur maximum once.',
    )
    def UBL_SR_01(self, ev):
        # (count(cac:ContractDocumentReference/cbc:ID) <= 1)
        return len(ev.nodes('cac:ContractDocumentReference/cbc:ID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-02]-Receive advice identifier shall occur maximum once',
    )
    def UBL_SR_02(self, ev):
        # (count(cac:ReceiptDocumentReference/cbc:ID) <= 1)
        return len(ev.nodes('cac:ReceiptDocumentReference/cbc:ID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-03]-Despatch advice identifier shall occur maximum once',
    )
    def UBL_SR_03(self, ev):
        # (count(cac:DespatchDocumentReference/cbc:ID) <= 1)
        return len(ev.nodes('cac:DespatchDocumentReference/cbc:ID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-04]-Invoice object identifier shall occur maximum once',
    )
    def UBL_SR_04(self, ev):
        return ev.xpath(ev.node, "(count(cac:AdditionalDocumentReference[cbc:DocumentTypeCode='130']/cbc:ID) <= 1)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-05]-Payment terms shall occur maximum once',
    )
    def UBL_SR_05(self, ev):
        # (count(cac:PaymentTerms/cbc:Note) <= 1)
        return len(ev.nodes('cac:PaymentTerms/cbc:Note')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-08]-Invoice period shall occur maximum once',
    )
    def UBL_SR_08(self, ev):
        # (count(cac:InvoicePeriod) <= 1)
        return len(ev.nodes('cac:InvoicePeriod')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-09]-Seller name shall occur maximum once',
    )
    def UBL_SR_09(self, ev):
        # (count(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName) <= 1)
        return len(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-10]-Seller trader name shall occur maximum once',
    )
    def UBL_SR_10(self, ev):
        # (count(cac:AccountingSupplierParty/cac:Party/cac:PartyName/cbc:Name) <= 1)
        return len(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyName/cbc:Name')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-11]-Seller legal registration identifier shall occur maximum once',
    )
    def UBL_SR_11(self, ev):
        # (count(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID) <= 1)
        return len(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-12]-Seller VAT identifier shall occur maximum once',
    )
    def UBL_SR_12(self, ev):
        return ev.xpath(ev.node, "(count(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme[translate(cbc:ID, 'vat', 'VAT') = 'VAT']]/cbc:CompanyID) <= 1)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-13]-Seller tax registration shall occur maximum once',
    )
    def UBL_SR_13(self, ev):
        return ev.xpath(ev.node, "(count(cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme[translate(cbc:ID, 'vat', 'VAT') != 'VAT']]/cbc:CompanyID) <= 1)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-14]-Seller additional legal information shall occur maximum once',
    )
    def UBL_SR_14(self, ev):
        # (count(cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalForm) <= 1)
        return len(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyLegalForm')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-15]-Buyer name shall occur maximum once',
    )
    def UBL_SR_15(self, ev):
        # (count(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName) <= 1)
        return len(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-16]-Buyer identifier shall occur maximum once',
    )
    def UBL_SR_16(self, ev):
        # (count(cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID) <= 1)
        return len(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-17]-Buyer legal registration identifier shall occur maximum once',
    )
    def UBL_SR_17(self, ev):
        # (count(cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID) <= 1)
        return len(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-18]-Buyer VAT identifier shall occur maximum once',
    )
    def UBL_SR_18(self, ev):
        return ev.xpath(ev.node, "(count(cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme[translate(cbc:ID, 'vat', 'VAT') = 'VAT']]/cbc:CompanyID) <= 1)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-24]-Deliver to information shall occur maximum once',
    )
    def UBL_SR_24(self, ev):
        # (count(cac:Delivery) <= 1)
        return len(ev.nodes('cac:Delivery')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-29]-Bank creditor reference shall occur maximum once',
    )
    def UBL_SR_29(self, ev):
        return ev.xpath(ev.node, "(count(//cac:PartyIdentification/cbc:ID[translate(@schemeID, 'sepa', 'SEPA') = 'SEPA']) <= 1)")

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-39]-Project reference shall occur maximum once.',
    )
    def UBL_SR_39(self, ev):
        # (count(cac:ProjectReference/cbc:ID) <= 1)
        return len(ev.nodes('cac:ProjectReference/cbc:ID')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-40]-Buyer trade name shall occur maximum once',
    )
    def UBL_SR_40(self, ev):
        # (count(cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name) <= 1)
        return len(ev.nodes('cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-44]-An Invoice may only have one unique PaymentID, but the PaymentID may be used for multiple PaymentMeans',
    )
    def UBL_SR_44(self, ev):
        # count(//cbc:PaymentID[not(preceding::cbc:PaymentID/. = .)]) <= 1
        return len({ev.string_value(element) for element in ev.elements(_PAYMENT_ID)}) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-45]-Due Date shall occur maximum once',
    )
    def UBL_SR_45(self, ev):
        # (count(cac:PaymentMeans/cbc:PaymentDueDate) <=1)
        return len(ev.nodes('cac:PaymentMeans/cbc:PaymentDueDate')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-46]-Payment means text shall occur maximum once',
    )
    def UBL_SR_46(self, ev):
        return ev.xpath(ev.node, '(count(cac:PaymentMeans/cbc:PaymentMeansCode/@name) <=1)')

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-47]-When there are more than one payment means code, they shall be equal',
    )
    def UBL_SR_47(self, ev):
        # count(//cbc:PaymentMeansCode[not(preceding::cbc:PaymentMeansCode/. = .)]) <= 1
        return len({ev.string_value(element) for element in ev.elements(_PAYMENT_MEANS_CODE)}) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX, message='[UBL-SR-49]-Value tax point date shall occur maximum once',
    )
    def UBL_SR_49(self, ev):
        # (count(cac:InvoicePeriod/cbc:DescriptionCode) <=1)
        return len(ev.nodes('cac:InvoicePeriod/cbc:DescriptionCode')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-54]-An Invoice shall contain maximum one Payment Card account (BG-18).',
    )
    def UBL_SR_54(self, ev):
        # count(cac:PaymentMeans/cac:CardAccount) <= 1
        return len(ev.nodes('cac:PaymentMeans/cac:CardAccount')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-55]-An Invoice shall contain maximum one Payment Mandate (BG-19).',
    )
    def UBL_SR_55(self, ev):
        # count(cac:PaymentMeans/cac:PaymentMandate) <= 1
        return len(ev.nodes('cac:PaymentMeans/cac:PaymentMandate')) <= 1

    @context(
        '/ubl:Invoice | /cn:CreditNote',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-56]-An Invoice shall contain maximum one Originator document reference identifier (BT-17).',
    )
    def UBL_SR_56(self, ev):
        # count(cac:OriginatorDocumentReference/cbc:ID) <= 1
        return len(ev.nodes('cac:OriginatorDocumentReference/cbc:ID')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX, message='[UBL-SR-34]-Invoice line note shall occur maximum once',
    )
    def UBL_SR_34(self, ev):
        # (count(cbc:Note) <= 1)
        return len(ev.nodes('cbc:Note')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-35]-Referenced purchase order line identifier shall occur maximum once',
    )
    def UBL_SR_35(self, ev):
        # (count(cac:OrderLineReference/cbc:LineID) <= 1)
        return len(ev.nodes('cac:OrderLineReference/cbc:LineID')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX, message='[UBL-SR-36]-Invoice line period shall occur maximum once',
    )
    def UBL_SR_36(self, ev):
        # (count(cac:InvoicePeriod) <= 1)
        return len(ev.nodes('cac:InvoicePeriod')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX, message='[UBL-SR-37]-Item price discount shall occur maximum once',
    )
    def UBL_SR_37(self, ev):
        # (count(cac:Price/cac:AllowanceCharge/cbc:Amount) <= 1)
        return len(ev.nodes('cac:Price/cac:AllowanceCharge/cbc:Amount')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-48]-Invoice lines shall have one and only one classified tax category.',
    )
    def UBL_SR_48(self, ev):
        # count(cac:Item/cac:ClassifiedTaxCategory) = 1
        return len(ev.nodes('cac:Item/cac:ClassifiedTaxCategory')) == 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX, message='[UBL-SR-50]-Item description shall occur maximum once',
    )
    def UBL_SR_50(self, ev):
        # count(cac:Item/cbc:Description) <= 1
        return len(ev.nodes('cac:Item/cbc:Description')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=UBL_SYNTAX, message='[UBL-SR-52]-Document reference shall occur maximum once',
    )
    def UBL_SR_52(self, ev):
        # count(cac:DocumentReference) <= 1
        return len(ev.nodes('cac:DocumentReference')) <= 1

    @context(
        'cac:PayeeParty',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-19]-Payee name shall occur maximum once, if the Payee is different from the Seller',
    )
    def UBL_SR_19(self, ev):
        return ev.xpath(ev.node, '(count(cac:PartyName/cbc:Name) <= 1) and ((cac:PartyName/cbc:Name) != (../cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName))')

    @context(
        'cac:PayeeParty',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-20]-Payee identifier shall occur maximum once, if the Payee is different from the Seller',
    )
    def UBL_SR_20(self, ev):
        return ev.xpath(ev.node, "(count(cac:PartyIdentification/cbc:ID[translate(@schemeID, 'sepa', 'SEPA') != 'SEPA']) <= 1) and ((cac:PartyName/cbc:Name) != (../cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName))")

    @context(
        'cac:PayeeParty',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-21]-Payee legal registration identifier shall occur maximum once, if the Payee is different from the Seller',
    )
    def UBL_SR_21(self, ev):
        return ev.xpath(ev.node, '(count(cac:PartyLegalEntity/cbc:CompanyID) <= 1) and ((cac:PartyName/cbc:Name) != (../cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName))')

    @context('cac:PaymentMeans', pattern=UBL_SYNTAX, message='[UBL-SR-26]-Payment reference shall occur maximum once')
    def UBL_SR_26(self, ev):
        # (count(cbc:PaymentID) <= 1)
        return len(ev.nodes('cbc:PaymentID')) <= 1

    @context('cac:PaymentMeans', pattern=UBL_SYNTAX, message='[UBL-SR-27]-Payment means text shall occur maximum once')
    def UBL_SR_27(self, ev):
        # (count(cbc:PaymentMeansCode) <= 1)
        return len(ev.nodes('cbc:PaymentMeansCode')) <= 1

    @context(
        'cac:PaymentMeans',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-28]-Mandate reference identifier shall occur maximum once',
    )
    def UBL_SR_28(self, ev):
        # (count(cac:PaymentMandate/cbc:ID) <= 1)
        return len(ev.nodes('cac:PaymentMandate/cbc:ID')) <= 1

    @context(
        'cac:BillingReference',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-06]-Preceding invoice reference shall occur maximum once',
    )
    def UBL_SR_06(self, ev):
        # (count(cac:InvoiceDocumentReference) <= 1)
        return len(ev.nodes('cac:InvoiceDocumentReference')) <= 1

    @context(
        'cac:BillingReference',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-07]-If there is a preceding invoice reference, the preceding invoice number shall be present',
    )
    def UBL_SR_07(self, ev):
        return ev.xpath(ev.node, '(cac:InvoiceDocumentReference/cbc:ID)')

    @context(
        'cac:TaxRepresentativeParty',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-22]-Seller tax representative name shall occur maximum once, if the Seller has a tax representative',
    )
    def UBL_SR_22(self, ev):
        # (count(cac:PartyName/cbc:Name) <= 1)
        return len(ev.nodes('cac:PartyName/cbc:Name')) <= 1

    @context(
        'cac:TaxRepresentativeParty',
        pattern=UBL_SYNTAX,
        message='[UBL-SR-23]-Seller tax representative VAT identifier shall occur maximum once, if the Seller has a tax representative',
    )
    def UBL_SR_23(self, ev):
        # (count(cac:PartyTaxScheme/cbc:CompanyID) <= 1)
        return len(ev.nodes('cac:PartyTaxScheme/cbc:CompanyID')) <= 1

    @context(
        'cac:TaxSubtotal',
        pattern=UBL_SYNTAX, message='[UBL-SR-32]-VAT exemption reason text shall occur maximum once',
    )
    def UBL_SR_32(self, ev):
        # (count(cac:TaxCategory/cbc:TaxExemptionReason) <= 1)
        return len(ev.nodes('cac:TaxCategory/cbc:TaxExemptionReason')) <= 1

    # -----------------------------------------------------------------------------------------------------------------
    # Pattern Codesmodel: code lists.
    #
    # The Schematron tests ``not(contains(normalize-space(X), ' ')) and contains(' <codes> ', concat(' ', normalize-space(X), ' '))``
    # are equivalent to ``normalize_space(X) in <codes>``.
    # -----------------------------------------------------------------------------------------------------------------

    @context(
        'cbc:InvoiceTypeCode | cbc:CreditNoteTypeCode',
        pattern=CODES_MODEL,
        message="[BR-CL-01]-The document type code MUST be coded by the invoice and credit note related code lists of "
                "UNTDID 1001.",
    )
    def BR_CL_01(self, ev):
        codes = INVOICE_TYPE_CODES if ev.nodes('self::cbc:InvoiceTypeCode') else CREDIT_NOTE_TYPE_CODES
        return ev.normalize_space(ev.node) in codes

    @context(
        'cbc:Amount | cbc:BaseAmount | cbc:PriceAmount | cbc:TaxAmount | cbc:TaxableAmount'
        ' | cbc:LineExtensionAmount | cbc:TaxExclusiveAmount | cbc:TaxInclusiveAmount | cbc:AllowanceTotalAmount'
        ' | cbc:ChargeTotalAmount | cbc:PrepaidAmount | cbc:PayableRoundingAmount | cbc:PayableAmount',
        pattern=CODES_MODEL, message="[BR-CL-03]-currencyID MUST be coded using ISO code list 4217 alpha-3",
    )
    def BR_CL_03(self, ev):
        return ev.normalize_space(ev.attr('currencyID')) in CURRENCY_CODES

    @context(
        'cbc:DocumentCurrencyCode',
        pattern=CODES_MODEL,
        message="[BR-CL-04]-Invoice currency code MUST be coded using ISO code list 4217 alpha-3",
    )
    def BR_CL_04(self, ev):
        return ev.normalize_space(ev.node) in CURRENCY_CODES

    @context(
        'cbc:TaxCurrencyCode',
        pattern=CODES_MODEL,
        message="[BR-CL-05]-Tax currency code MUST be coded using ISO code list 4217 alpha-3",
    )
    def BR_CL_05(self, ev):
        return ev.normalize_space(ev.node) in CURRENCY_CODES

    @context(
        'cac:InvoicePeriod/cbc:DescriptionCode',
        pattern=CODES_MODEL,
        message="[BR-CL-06]-Value added tax point date code MUST be coded using a restriction of UNTDID 2005.",
    )
    def BR_CL_06(self, ev):
        return ev.normalize_space(ev.node) in INVOICE_PERIOD_DESCRIPTION_CODES

    @context(
        "cac:AdditionalDocumentReference[cbc:DocumentTypeCode = '130']/cbc:ID[@schemeID]"
        " | cac:DocumentReference[cbc:DocumentTypeCode = '130']/cbc:ID[@schemeID]",
        pattern=CODES_MODEL,
        message="[BR-CL-07]-Object identifier identification scheme identifier MUST be coded using a restriction of "
                "UNTDID 1153.",
    )
    def BR_CL_07(self, ev):
        return ev.normalize_space(ev.attr('schemeID')) in OBJECT_IDENTIFIER_SCHEMES

    @context(
        'cac:PartyIdentification/cbc:ID[@schemeID]',
        pattern=CODES_MODEL,
        message="[BR-CL-10]-Any identifier identification scheme identifier MUST be coded using one of the ISO 6523 ICD "
                "list.",
    )
    def BR_CL_10(self, ev):
        scheme = ev.normalize_space(ev.attr('schemeID'))
        if scheme in ICD_SCHEMES:
            return True
        # The SEPA creditor identifier is only allowed for the seller and the payee.
        return scheme == 'SEPA' and (
            bool(ev.nodes('ancestor::cac:AccountingSupplierParty')) or bool(ev.nodes('ancestor::cac:PayeeParty'))
        )

    @context(
        'cac:PartyLegalEntity/cbc:CompanyID[@schemeID]',
        pattern=CODES_MODEL,
        message="[BR-CL-11]-Any registration identifier identification scheme identifier MUST be coded using one of "
                "the ISO 6523 ICD list.",
    )
    def BR_CL_11(self, ev):
        return ev.normalize_space(ev.attr('schemeID')) in ICD_SCHEMES

    @context(
        'cac:CommodityClassification/cbc:ItemClassificationCode[@listID]',
        pattern=CODES_MODEL,
        message="[BR-CL-13]-Item classification identifier identification scheme identifier MUST be coded using one "
                "of the UNTDID 7143 list.",
    )
    def BR_CL_13(self, ev):
        return ev.normalize_space(ev.attr('listID')) in ITEM_CLASSIFICATION_SCHEMES

    @context(
        'cac:Country/cbc:IdentificationCode',
        pattern=CODES_MODEL,
        message="[BR-CL-14]-Country codes in an invoice MUST be coded using ISO code list 3166-1",
    )
    def BR_CL_14(self, ev):
        return ev.normalize_space(ev.node) in COUNTRY_CODES

    @context(
        'cac:OriginCountry/cbc:IdentificationCode',
        pattern=CODES_MODEL,
        message="[BR-CL-15]-Country codes in an invoice MUST be coded using ISO code list 3166-1",
    )
    def BR_CL_15(self, ev):
        return ev.normalize_space(ev.node) in COUNTRY_CODES

    @context(
        'cac:PaymentMeans/cbc:PaymentMeansCode',
        pattern=CODES_MODEL,
        message="[BR-CL-16]-Payment means in an invoice MUST be coded using UNCL4461 code list",
    )
    def BR_CL_16(self, ev):
        return ev.normalize_space(ev.node) in PAYMENT_MEANS_CODES

    @context(
        'cac:TaxCategory/cbc:ID',
        pattern=CODES_MODEL,
        message="[BR-CL-17]-Invoice tax categories MUST be coded using UNCL5305 code list",
    )
    def BR_CL_17(self, ev):
        return ev.normalize_space(ev.node) in VAT_CATEGORY_CODES

    @context(
        'cac:ClassifiedTaxCategory/cbc:ID',
        pattern=CODES_MODEL,
        message="[BR-CL-18]-Invoice tax categories MUST be coded using UNCL5305 code list",
    )
    def BR_CL_18(self, ev):
        return ev.normalize_space(ev.node) in VAT_CATEGORY_CODES

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'false'"
        " or normalize-space(.) = '0']]/cbc:AllowanceChargeReasonCode",
        pattern=CODES_MODEL,
        message="[BR-CL-19]-Coded allowance reasons MUST belong to the UNCL 5189 code list",
    )
    def BR_CL_19(self, ev):
        return ev.normalize_space(ev.node) in ALLOWANCE_REASON_CODES

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator[normalize-space(.) = 'true'"
        " or normalize-space(.) = '1']]/cbc:AllowanceChargeReasonCode",
        pattern=CODES_MODEL,
        message="[BR-CL-20]-Coded charge reasons MUST belong to the UNCL 7161 code list",
    )
    def BR_CL_20(self, ev):
        return ev.normalize_space(ev.node) in CHARGE_REASON_CODES

    @context(
        'cac:StandardItemIdentification/cbc:ID[@schemeID]',
        pattern=CODES_MODEL,
        message="[BR-CL-21]-Item standard identifier scheme identifier MUST belong to the ISO 6523 ICD code list",
    )
    def BR_CL_21(self, ev):
        return ev.normalize_space(ev.attr('schemeID')) in ICD_SCHEMES

    @context(
        'cbc:TaxExemptionReasonCode',
        pattern=CODES_MODEL,
        message="[BR-CL-22]-Tax exemption reason code identifier scheme identifier MUST belong to the CEF VATEX code "
                "list",
    )
    def BR_CL_22(self, ev):
        return ev.normalize_space(ev.node).upper() in VAT_EXEMPTION_REASON_CODES

    @context(
        'cbc:InvoicedQuantity[@unitCode] | cbc:BaseQuantity[@unitCode] | cbc:CreditedQuantity[@unitCode]',
        pattern=CODES_MODEL,
        message="[BR-CL-23]-Unit code MUST be coded according to the UN/ECE Recommendation 20 with Rec 21 extension",
    )
    def BR_CL_23(self, ev):
        return ev.normalize_space(ev.attr('unitCode')) in UNIT_CODES

    @context(
        'cbc:EmbeddedDocumentBinaryObject[@mimeCode]',
        pattern=CODES_MODEL,
        message="[BR-CL-24]-For Mime code in attribute use MIMEMediaType.",
    )
    def BR_CL_24(self, ev):
        return ev.attr('mimeCode') in MIME_CODES

    @context(
        'cbc:EndpointID[@schemeID]',
        pattern=CODES_MODEL,
        message="[BR-CL-25]-Endpoint identifier scheme identifier MUST belong to the CEF EAS code list",
    )
    def BR_CL_25(self, ev):
        return ev.normalize_space(ev.attr('schemeID')) in ELECTRONIC_ADDRESS_SCHEMES

    @context(
        'cac:DeliveryLocation/cbc:ID[@schemeID]',
        pattern=CODES_MODEL,
        message="[BR-CL-26]-Delivery location identifier scheme identifier MUST belong to the ISO 6523 ICD code list",
    )
    def BR_CL_26(self, ev):
        return ev.normalize_space(ev.attr('schemeID')) in ICD_SCHEMES
