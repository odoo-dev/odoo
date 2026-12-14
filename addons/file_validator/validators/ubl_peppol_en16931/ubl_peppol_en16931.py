# Part of Odoo. See LICENSE file for full copyright and licensing details.
import math
import re
from decimal import Decimal

from ..abstract_tree_validator import WARNING, AbstractTreeValidator, context
from ..ubl_common import UBL_NAMESPACES as NS
from .code_lists import EAID, ISO4217, MIMECODE, UNCL2005, UNCL5189, UNCL7161

# Patterns of the Schematron. They have no id, except 'german-rules': they are named after their comment.
EMPTY_ELEMENTS = 'empty-elements'
CREDIT_NOTE_TRANSACTION_RULES = 'credit-note-transaction-rules'
TRANSACTION_RULES = 'transaction-rules'
NORWAY = 'norway'
DENMARK = 'denmark'
ITALY = 'italy'
SWEDEN = 'sweden'
GREECE_SENDER = 'greece-sender'
GREECE_SENDER_AND_RECEIVER = 'greece-sender-and-receiver'
ICELAND = 'iceland'
NETHERLANDS = 'netherlands'
GERMANY = 'german-rules'
RESTRICTED_CODE_LISTS = 'restricted-code-lists'

SPECIFICATION_IDENTIFIER = 'urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0'
SUPPLIER_COUNTRY_CODE = 'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode'
CUSTOMER_COUNTRY_CODE = 'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode'
COUNTRY_CODE = 'cac:PostalAddress/cac:Country/cbc:IdentificationCode'

# Pattern <let> and constants of the rules.
GREEK_DATE_RE = re.compile(r'(0?[1-9]|[12][0-9]|3[01])[-\\/ ]?(0?[1-9]|1[0-2])[-\\/ ]?(19|20)[0-9]{2}')  # $dateRegExp
GREEK_DOCUMENT_TYPES = ('1.1', '1.6', '2.1', '2.4', '5.1', '5.2', '')  # $greekDocumentType (tokenize keeps the last '')
SUPPORTED_VAT_CODES = frozenset(('S', 'Z', 'E', 'AE', 'K', 'G', 'L', 'M'))
SUPPORTED_INVOICE_TYPE_CODES = frozenset(('326', '380', '384', '389', '381', '875', '876', '877'))
# The XPath regular expressions translated in Python: '$' only matches at the end of the string ('\Z'), '\s' is
# [ \t\n\r], '.' does not match '\n' and '\r'.
SKONTO_RE = re.compile(  # $XR-SKONTO-REGEX
    r'(?:^|\r?\n)#SKONTO#TAGE=[0-9]+#PROZENT=[0-9]+\.[0-9]{2}(?:#BASISBETRAG=-?[0-9]+\.[0-9]{2})?#\Z',
)
EMAIL_RE = re.compile(r'[^@ \t\n\r]+@(?:[^@. \t\n\r]+\.)+[^@. \t\n\r]+')  # $XR-EMAIL-REGEX (fullmatch)
URL_RE = re.compile(r'[a-zA-Z][a-zA-Z0-9+.-]+:')  # $XR-URL-REGEX
IBAN_RE = re.compile(r'[A-Z]{2}[0-9]{2}[a-zA-Z0-9]{0,30}')


def _is_valid_iban(value):
    r""" matches(normalize-space(replace(<value>, '([ \n\r\t\s])', '')), '^[A-Z]{2}[0-9]{2}[a-zA-Z0-9]{0,30}$') and
    xs:integer(<the IBAN, its first 4 characters moved to the end, with the letters converted to numbers>) mod 97 = 1
    """
    iban = re.sub(r'[ \t\n\r]', '', value)
    if not IBAN_RE.fullmatch(iban):
        return False
    rearranged = iban[4:] + iban[:2].upper() + iban[2:4]
    return int(''.join(str(ord(char) - 55 if ord(char) > 64 else ord(char) - 48) for char in rearranged)) % 97 == 1


PROFILE_INVOICE_TYPE_CODES = frozenset((
    '71', '80', '82', '84', '102', '218', '219', '326', '331', '380', '382', '383', '384', '386', '388', '393', '395',
    '553', '575', '623', '780', '817', '870', '875', '876', '877',
))
PROFILE_CREDIT_NOTE_TYPE_CODES = frozenset(('381', '396', '81', '83', '532'))


class UBLPeppolEn16931(AbstractTreeValidator):
    """ Rules for Peppol BIS 3.0 Billing: port of PEPPOL-EN16931-UBL.sch (release 3.0.21, May 2026).

    One method per assertion of the Schematron (PEPPOL-EN16931-UBL.sch, next to this module), in the same order: the
    order matters for the first-match semantics within a pattern (see ``@context``).

    The rule contexts are the ones of the Schematron, evaluated by lxml in XPath 1.0. Their XPath 2.0 parts are
    translated:

    - ``normalize-space()``, ``upper-case()`` and ``substring()`` raise an error with several items, which makes the rule
      not match: ``normalize-space(cbc:X) = 'v'`` is preceded by ``count(cbc:X) = 1`` (``<= 1`` when the test is also
      true without ``cbc:X``);
    - ``upper-case(x) = 'V'`` becomes ``translate(x, <lower case letters>, <upper case letters>) = 'V'``, the lower
      case letters including the dotless i (U+0131) and the long s (U+017F), that upper-case() maps to 'I' and 'S';
    - ``x = ('a', 'b')`` and ``some $code in tokenize('a b', '\\s') satisfies x = $code`` become ``(x = 'a' or x = 'b')``,
      ``exists(x)`` becomes ``x``;
    - the Swedish contexts look for the parties anywhere in the document, in their predicate: the expensive
      ``//cac:AccountingSupplierParty/cac:Party[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE']`` is
      replaced by the variable ``$swedishSupplier`` (``$swedishCustomer`` for the customer, and
      ``$swedishSupplierWithSwedishVAT`` when it also has a Swedish VAT number, an XPath 2.0 path ending with
      ``substring()``), defined in ``_prepare``.
    """

    namespaces = NS

    # -----------------------------------------------------------------------------------------------------------------
    # Global variables of the Schematron (<let>): one method per variable, _let_<name>, giving the value of $<name>.
    # The variables whose value doesn't depend on the document (code lists, regular expressions) are constants.
    # -----------------------------------------------------------------------------------------------------------------

    def _prepare(self, ev):
        super()._prepare(ev)
        # In the order of the Schematron: a variable can use the previous ones.
        ev.let('profile', self._let_profile)
        ev.let('supplierCountry', self._let_supplierCountry)
        ev.let('customerCountry', self._let_customerCountry)
        ev.let('supplierCountryIsDE', self._let_supplierCountryIsDE)
        ev.let('customerCountryIsDE', self._let_customerCountryIsDE)
        ev.let('documentCurrencyCode', self._let_documentCurrencyCode)
        ev.let('DKSupplierCountry', self._let_DKSupplierCountry)
        ev.let('DKCustomerCountry', self._let_DKCustomerCountry)
        ev.let('isGreekSender', self._let_isGreekSender)
        ev.let('isGreekReceiver', self._let_isGreekReceiver)
        ev.let('isGreekSenderandReceiver', self._let_isGreekSenderandReceiver)
        ev.let('accountingSupplierCountry', self._let_accountingSupplierCountry)
        ev.let('tokenizedUblIssueDate', self._let_tokenizedUblIssueDate)
        ev.let('SupplierCountry', self._let_SupplierCountry)
        ev.let('CustomerCountry', self._let_CustomerCountry)
        ev.let('supplierCountryIsNL', self._let_supplierCountryIsNL)
        ev.let('customerCountryIsNL', self._let_customerCountryIsNL)
        ev.let('taxRepresentativeCountryIsNL', self._let_taxRepresentativeCountryIsNL)
        # Not variables of the Schematron: necessary conditions of the Swedish rule contexts (SE_*), which look for the
        # parties anywhere in the document.
        ev.let('swedishSupplier', self._let_swedishSupplier)
        ev.let('swedishSupplierWithSwedishVAT', self._let_swedishSupplierWithSwedishVAT)
        ev.let('swedishCustomer', self._let_swedishCustomer)

    def _let_profile(self, ev):
        if ev.normalize_space(ev.only(ev.nodes('/*/cbc:ProfileID'))) in (
            'urn:fdc:peppol.eu:2017:poacc:billing:01:1.0',
            'urn:peppol:france:billing:regulated',
            'urn:peppol:france:billing:non-regulated',
        ):
            return '01'
        if ev.normalize_space(ev.only(ev.nodes('/*/cbc:ProfileID'))) == 'urn:peppol:bis:billing_with_response':
            return '02'
        return 'Unknown'

    def _let_supplierCountry(self, ev):
        if ev.only(self._vat_prefixes(ev, '/*/cac:AccountingSupplierParty/cac:Party')):
            return ev.normalize_space(ev.only(self._vat_prefixes(ev, '/*/cac:AccountingSupplierParty/cac:Party'))).upper()
        if ev.only(self._vat_prefixes(ev, '/*/cac:TaxRepresentativeParty')):
            return ev.normalize_space(ev.only(self._vat_prefixes(ev, '/*/cac:TaxRepresentativeParty'))).upper()
        if ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'):
            return ev.normalize_space(ev.only(ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'))).upper()
        return 'XX'

    def _let_customerCountry(self, ev):
        if ev.only(self._vat_prefixes(ev, '/*/cac:AccountingCustomerParty/cac:Party')):
            return ev.normalize_space(ev.only(self._vat_prefixes(ev, '/*/cac:AccountingCustomerParty/cac:Party'))).upper()
        if ev.nodes(f'/*/{CUSTOMER_COUNTRY_CODE}'):
            return ev.normalize_space(ev.only(ev.nodes(f'/*/{CUSTOMER_COUNTRY_CODE}'))).upper()
        return 'XX'

    def _let_supplierCountryIsDE(self, ev):
        return ev.normalize_space(ev.only(ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'))).upper() == 'DE'

    def _let_customerCountryIsDE(self, ev):
        return ev.normalize_space(ev.only(ev.nodes(f'/*/{CUSTOMER_COUNTRY_CODE}'))).upper() == 'DE'

    def _let_documentCurrencyCode(self, ev):
        return ev.nodes('/*/cbc:DocumentCurrencyCode')

    def _let_DKSupplierCountry(self, ev):
        return ev.concat(
            ev.only(ev.nodes(f'/ubl-creditnote:CreditNote/{SUPPLIER_COUNTRY_CODE}')),
            ev.only(ev.nodes(f'/ubl-invoice:Invoice/{SUPPLIER_COUNTRY_CODE}')),
        )

    def _let_DKCustomerCountry(self, ev):
        return ev.concat(
            ev.only(ev.nodes(f'/ubl-creditnote:CreditNote/{CUSTOMER_COUNTRY_CODE}')),
            ev.only(ev.nodes(f'/ubl-invoice:Invoice/{CUSTOMER_COUNTRY_CODE}')),
        )

    def _let_isGreekSender(self, ev):
        return ev.variables['supplierCountry'] == 'GR' or ev.variables['supplierCountry'] == 'EL'

    def _let_isGreekReceiver(self, ev):
        return ev.variables['customerCountry'] == 'GR' or ev.variables['customerCountry'] == 'EL'

    def _let_isGreekSenderandReceiver(self, ev):
        return ev.variables['isGreekSender'] and ev.variables['isGreekReceiver']

    def _let_accountingSupplierCountry(self, ev):
        if ev.only(self._vat_prefixes(ev, '/*/cac:AccountingSupplierParty/cac:Party')):
            return ev.normalize_space(ev.only(self._vat_prefixes(ev, '/*/cac:AccountingSupplierParty/cac:Party'))).upper()
        if ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'):
            return ev.normalize_space(ev.only(ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'))).upper()
        return 'XX'

    def _let_tokenizedUblIssueDate(self, ev):
        return ev.tokenize(ev.string_value(ev.only(ev.nodes('/*/cbc:IssueDate'))), '-')

    def _let_SupplierCountry(self, ev):
        return ev.concat(
            ev.only(ev.nodes(f'/ubl-creditnote:CreditNote/{SUPPLIER_COUNTRY_CODE}')),
            ev.only(ev.nodes(f'/ubl-invoice:Invoice/{SUPPLIER_COUNTRY_CODE}')),
        )

    def _let_CustomerCountry(self, ev):
        return ev.concat(
            ev.only(ev.nodes(f'/ubl-creditnote:CreditNote/{CUSTOMER_COUNTRY_CODE}')),
            ev.only(ev.nodes(f'/ubl-invoice:Invoice/{CUSTOMER_COUNTRY_CODE}')),
        )

    def _let_supplierCountryIsNL(self, ev):
        return ev.normalize_space(ev.only(ev.nodes(f'/*/{SUPPLIER_COUNTRY_CODE}'))).upper() == 'NL'

    def _let_customerCountryIsNL(self, ev):
        return ev.normalize_space(ev.only(ev.nodes(f'/*/{CUSTOMER_COUNTRY_CODE}'))).upper() == 'NL'

    def _let_taxRepresentativeCountryIsNL(self, ev):
        return ev.normalize_space(ev.only(ev.nodes(f'/*/cac:TaxRepresentativeParty/{COUNTRY_CODE}'))).upper() == 'NL'

    def _let_swedishSupplier(self, ev):
        """ exists(//cac:AccountingSupplierParty/cac:Party[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE']) """
        return bool(self._swedish_parties(ev, '//cac:AccountingSupplierParty/cac:Party'))

    def _let_swedishSupplierWithSwedishVAT(self, ev):
        """ exists(//cac:AccountingSupplierParty/cac:Party[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE'
        and cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT']/substring(cbc:CompanyID, 1, 2) = 'SE'])
        """
        return any(
            self._has_swedish_vat(ev, party)
            for party in self._swedish_parties(ev, '//cac:AccountingSupplierParty/cac:Party')
        )

    def _let_swedishCustomer(self, ev):
        """ exists(//cac:AccountingCustomerParty/cac:Party[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE']) """
        return bool(self._swedish_parties(ev, '//cac:AccountingCustomerParty/cac:Party'))

    # -----------------------------------------------------------------------------------------------------------------
    # Functions of the Schematron (u:<name>): one method per function, _u_<name>.
    # -----------------------------------------------------------------------------------------------------------------

    def _u_gln(self, ev, val):
        length = len(val) - 1
        digits = [ord(char) - 48 for char in reversed(val[:length])]
        weighted_sum = sum(digits[i] * (1 + ev.mod(i + 1, 2) * 2) for i in range(length))
        return ev.mod(10 - ev.mod(weighted_sum, 10), 10) == ev.number(val[length:length + 1])

    def _u_slack(self, ev, exp, val, slack):
        return exp + slack >= val and exp - slack <= val

    def _u_mod11(self, ev, val):
        length = len(val) - 1
        digits = [ord(char) - 48 for char in reversed(val[:length])]
        weighted_sum = sum(digits[i] * (ev.mod(i, 6) + 2) for i in range(length))
        return ev.number(val) > 0 and ev.mod(11 - ev.mod(weighted_sum, 11), 11) == ev.number(val[length:length + 1])

    def _u_mod97_0208(self, ev, val):
        checkdigits = val[8:10]
        calculated_digits = str(97 - ev.mod(ev.to_integer(val[0:8]), 97))
        return ev.number(checkdigits) == ev.number(calculated_digits)

    def _u_checkCodiceIPA(self, ev, arg):
        allowed_characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
        return len(ev.translate(arg, allowed_characters, '')) == 0 and len(arg) == 6

    def _u_checkCF(self, ev, arg):
        if len(arg) == 16 or len(arg) == 11:
            if len(arg) == 16:
                return self._u_checkCF16(ev, arg)
            return ev.castable_as_integer(arg)
        return False

    def _u_checkCF16(self, ev, arg):
        allowed_characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
        return (
            len(ev.translate(arg[0:6], allowed_characters, '')) == 0
            and ev.castable_as_integer(arg[6:8])
            and len(ev.translate(arg[8:9], allowed_characters, '')) == 0
            and ev.castable_as_integer(arg[9:11])
            # (substring($arg,12,3) castable as xs:string) is always true.
            and ev.castable_as_integer(arg[14:15])
            and len(ev.translate(arg[15:16], allowed_characters, '')) == 0
        )

    def _u_checkPIVAseIT(self, ev, arg):
        paese = arg[0:2]
        codice = arg[2:]
        if paese == 'IT' or paese == 'it':
            return len(codice) == 11 and self._u_checkPIVA(ev, codice) == 0
        return True

    def _u_checkPIVA(self, ev, arg):
        if not ev.castable_as_integer(arg):
            return 1
        return ev.mod(self._u_addPIVA(ev, arg, 0), 10)

    def _u_addPIVA(self, ev, arg, pari):
        tappo = 0 if not ev.castable_as_integer(arg) else 1
        if tappo == 0:
            mapper = 0
        elif pari == 1:
            # substring('0246813579', xs:integer(substring($arg,1,1)) + 1, 1)
            mapper = ev.to_integer('0246813579'[ev.to_integer(arg[0:1])])
        else:
            mapper = ev.to_integer(arg[0:1])
        if tappo == 0:
            return mapper
        return mapper + self._u_addPIVA(ev, arg[1:], 1 if pari == 0 else 0)

    def _u_abn(self, ev, val):
        if len(val) < 11:
            return False  # string-to-codepoints(substring(...)) of a missing character is (): the test is () = 0.
        weights = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)
        weighted_sum = (ord(val[0]) - 49) * weights[0] + sum((ord(val[i]) - 48) * weights[i] for i in range(1, 11))
        return ev.mod(weighted_sum, 89) == 0

    def _u_TinVerification(self, ev, val):
        # $digits[n] is the n-th character: number() of a missing one is NaN, as number('').
        checksum = (
            ev.number(val[7:8]) * 2
            + ev.number(val[6:7]) * 4
            + ev.number(val[5:6]) * 8
            + ev.number(val[4:5]) * 16
            + ev.number(val[3:4]) * 32
            + ev.number(val[2:3]) * 64
            + ev.number(val[1:2]) * 128
            + ev.number(val[0:1]) * 256
        )
        return ev.mod(ev.mod(checksum, 11), 10) == ev.number(val[8:9])

    def _u_checkSEOrgnr(self, ev, number):
        if not re.fullmatch(r'\d+', number):  # matches($number, '^\d+$'): \d also matches the non-ASCII digits.
            return False
        main_part = number[0:9]
        check_digit = number[9:10]
        digits = [ev.number(char) for char in reversed(main_part)]  # NaN for the non-ASCII digits
        total = ev.to_integer(float(sum(
            ev.mod(digit * 2, 10) + ev.idiv(digit * 2, 10) if pos % 2 == 1 else digit
            for pos, digit in enumerate(digits, start=1)
        )))
        calculated_check_digit = ev.mod(10 - ev.mod(total, 10), 10)
        return calculated_check_digit == ev.number(check_digit)

    def _vat_prefixes(self, ev, party_path):
        """ <party_path>/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT']/substring(cbc:CompanyID, 1, 2)

        A sequence of strings: its effective boolean value, in ``if (...)``, is an error when it has several items, as
        ``ev.only``.
        """
        return [
            ev.string_value(ev.only(ev.nodes('cbc:CompanyID', party_tax_scheme)))[:2]
            for party_tax_scheme in ev.nodes(f'{party_path}/cac:PartyTaxScheme')
            if 'VAT' in self._strings(ev, party_tax_scheme, 'cac:TaxScheme/cbc:ID')
        ]

    def _swedish_parties(self, ev, path):
        """ <path>[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE'] """
        return [party for party in ev.nodes(path) if 'SE' in self._strings(ev, party, COUNTRY_CODE)]

    @context(
        '//*[not(*) and not(normalize-space())]',
        pattern=EMPTY_ELEMENTS,
        message="[PEPPOL-EN16931-R008]-Document MUST not contain empty elements.",
    )
    def PEPPOL_EN16931_R008(self, ev):
        return False

    # -------------------------------------------------------------------------
    # Transaction rules: credit note
    # -------------------------------------------------------------------------

    @context(
        'ubl-creditnote:CreditNote',
        pattern=CREDIT_NOTE_TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R080]-Only one project reference is allowed on document level",
    )
    def PEPPOL_EN16931_R080(self, ev):
        return sum(
            1
            for reference in ev.nodes('cac:AdditionalDocumentReference')
            if any(ev.string_value(code) == '50' for code in ev.nodes('cbc:DocumentTypeCode', reference))
        ) <= 1

    # -------------------------------------------------------------------------
    # Transaction rules
    # -------------------------------------------------------------------------

    # Document level

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES, message="[PEPPOL-EN16931-R001]-Business process MUST be provided.",
    )
    def PEPPOL_EN16931_R001(self, ev):
        return bool(ev.nodes('cbc:ProfileID'))

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R007]-Business process MUST have an approved identifier.",
    )
    def PEPPOL_EN16931_R007(self, ev):
        return ev.variables['profile'] != 'Unknown'

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R002]-No more than one note is allowed on document level, unless both the buyer and "
                "seller are German organizations.",
    )
    def PEPPOL_EN16931_R002(self, ev):
        return len(ev.nodes('cbc:Note')) <= 1 or ev.variables.all('supplierCountryIsDE', 'customerCountryIsDE')

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R003]-A buyer reference or purchase order reference MUST be provided.",
    )
    def PEPPOL_EN16931_R003(self, ev):
        return bool(ev.nodes('cbc:BuyerReference')) or bool(ev.nodes('cac:OrderReference/cbc:ID'))

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R004]-Specification identifier MUST begin with the value "
                "'urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0' and follow the format "
                "rules for the identifier.",
    )
    def PEPPOL_EN16931_R004(self, ev):
        customization_id = ev.normalize_space(ev.only(ev.nodes('cbc:CustomizationID/text()')))
        return customization_id.startswith(SPECIFICATION_IDENTIFIER) and '::' not in customization_id

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R053]-Only one tax total with tax subtotals MUST be provided.",
    )
    def PEPPOL_EN16931_R053(self, ev):
        return sum(
            1 for tax_total in ev.nodes('cac:TaxTotal') if bool(ev.nodes('cac:TaxSubtotal', tax_total))
        ) == 1

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R054]-Only one tax total without tax subtotals MUST be provided when tax currency "
                "code is provided.",
    )
    def PEPPOL_EN16931_R054(self, ev):
        expected_count = 1 if bool(ev.nodes('cbc:TaxCurrencyCode')) else 0
        return sum(
            1 for tax_total in ev.nodes('cac:TaxTotal') if not ev.nodes('cac:TaxSubtotal', tax_total)
        ) == expected_count

    @context(
        'ubl-creditnote:CreditNote | ubl-invoice:Invoice',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R055]-Invoice total VAT amount and Invoice total VAT amount in accounting currency "
                "MUST have the same operational sign",
    )
    def PEPPOL_EN16931_R055(self, ev):
        tax_currency_codes = ev.nodes('cbc:TaxCurrencyCode')
        if not tax_currency_codes:
            return True
        tax_amounts = ev.nodes('cac:TaxTotal/cbc:TaxAmount')
        if not tax_amounts:
            return False
        # cac:TaxTotal/cbc:TaxAmount[@currencyID = normalize-space(../../cbc:XxxCurrencyCode)]
        tax_currency = ev.normalize_space(ev.only(tax_currency_codes))
        document_currency = ev.normalize_space(ev.only(ev.nodes('cbc:DocumentCurrencyCode')))
        in_tax_currency = [amount for amount in tax_amounts if ev.attr('currencyID', amount) == tax_currency]
        in_document_currency = [amount for amount in tax_amounts if ev.attr('currencyID', amount) == document_currency]

        def any_amount(amounts, predicate):
            # General comparison of untyped values with a number: they are converted to xs:double. Saxon, the reference
            # implementation, then compares an untyped NaN as greater than any number (like Java's Double.compare).
            return any(predicate(math.inf if math.isnan(value := ev.to_double(amount)) else value) for amount in amounts)

        return (
            (any_amount(in_tax_currency, lambda amount: amount <= 0) and any_amount(in_document_currency, lambda amount: amount <= 0))
            or (any_amount(in_tax_currency, lambda amount: amount >= 0) and any_amount(in_document_currency, lambda amount: amount >= 0))
        )

    @context(
        'cbc:TaxCurrencyCode',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R005]-VAT accounting currency code MUST be different from invoice currency code when "
                "provided.",
    )
    def PEPPOL_EN16931_R005(self, ev):
        return (
            ev.normalize_space(ev.only(ev.nodes('text()')))
            != ev.normalize_space(ev.only(ev.nodes('../cbc:DocumentCurrencyCode/text()')))
        )

    # Accounting customer

    @context(
        'cac:AccountingCustomerParty/cac:Party',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R010]-Buyer electronic address MUST be provided",
    )
    def PEPPOL_EN16931_R010(self, ev):
        return bool(ev.nodes('cbc:EndpointID'))

    # Accounting supplier

    @context(
        'cac:AccountingSupplierParty/cac:Party',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R020]-Seller electronic address MUST be provided",
    )
    def PEPPOL_EN16931_R020(self, ev):
        return bool(ev.nodes('cbc:EndpointID'))

    # Allowance/Charge (document level/line level)

    @context(
        'ubl-invoice:Invoice/cac:AllowanceCharge[cbc:MultiplierFactorNumeric and not(cbc:BaseAmount)]'
        ' | ubl-invoice:Invoice/cac:InvoiceLine/cac:AllowanceCharge[cbc:MultiplierFactorNumeric'
        ' and not(cbc:BaseAmount)] | ubl-creditnote:CreditNote/cac:AllowanceCharge[cbc:MultiplierFactorNumeric'
        ' and not(cbc:BaseAmount)] | ubl-creditnote:CreditNote/cac:CreditNoteLine/cac:AllowanceCharge'
        '[cbc:MultiplierFactorNumeric and not(cbc:BaseAmount)]',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R041]-Allowance/charge base amount MUST be provided when allowance/charge percentage "
                "is provided.",
    )
    def PEPPOL_EN16931_R041(self, ev):
        return False

    @context(
        'ubl-invoice:Invoice/cac:AllowanceCharge[not(cbc:MultiplierFactorNumeric) and cbc:BaseAmount]'
        ' | ubl-invoice:Invoice/cac:InvoiceLine/cac:AllowanceCharge[not(cbc:MultiplierFactorNumeric)'
        ' and cbc:BaseAmount] | ubl-creditnote:CreditNote/cac:AllowanceCharge[not(cbc:MultiplierFactorNumeric)'
        ' and cbc:BaseAmount] | ubl-creditnote:CreditNote/cac:CreditNoteLine/cac:AllowanceCharge'
        '[not(cbc:MultiplierFactorNumeric) and cbc:BaseAmount]',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R042]-Allowance/charge percentage MUST be provided when allowance/charge base amount "
                "is provided.",
    )
    def PEPPOL_EN16931_R042(self, ev):
        return False

    @context(
        'ubl-invoice:Invoice/cac:AllowanceCharge | ubl-invoice:Invoice/cac:InvoiceLine/cac:AllowanceCharge'
        ' | ubl-creditnote:CreditNote/cac:AllowanceCharge'
        ' | ubl-creditnote:CreditNote/cac:CreditNoteLine/cac:AllowanceCharge',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R040]-Allowance/charge amount must equal base amount * percentage/100 if base amount "
                "and percentage exists",
    )
    def PEPPOL_EN16931_R040(self, ev):
        multiplier_factors = ev.nodes('cbc:MultiplierFactorNumeric')
        base_amounts = ev.nodes('cbc:BaseAmount')
        if not (multiplier_factors and base_amounts):
            return True
        amounts = ev.nodes('cbc:Amount')
        amount = ev.to_decimal(ev.only(amounts)) if amounts else Decimal(0)
        expected_amount = ev.to_decimal(ev.only(base_amounts)) * ev.to_decimal(ev.only(multiplier_factors)) / 100
        return self._u_slack(ev, amount, expected_amount, Decimal('0.02'))

    @context(
        'ubl-invoice:Invoice/cac:AllowanceCharge | ubl-invoice:Invoice/cac:InvoiceLine/cac:AllowanceCharge'
        ' | ubl-creditnote:CreditNote/cac:AllowanceCharge'
        ' | ubl-creditnote:CreditNote/cac:CreditNoteLine/cac:AllowanceCharge',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R043]-Allowance/charge ChargeIndicator value MUST equal 'true' or 'false'",
    )
    def PEPPOL_EN16931_R043(self, ev):
        return ev.normalize_space(ev.only(ev.nodes('cbc:ChargeIndicator/text()'))) in ('true', 'false')

    # Payment

    @context(
        "cac:PaymentMeans[count(cbc:PaymentMeansCode) = 1 and (normalize-space(cbc:PaymentMeansCode) = '49'"
        " or normalize-space(cbc:PaymentMeansCode) = '59')]",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R061]-Mandate reference MUST be provided for direct debit.",
    )
    def PEPPOL_EN16931_R061(self, ev):
        return bool(ev.nodes('cac:PaymentMandate/cbc:ID'))

    # Currency

    @context(
        'cbc:Amount | cbc:BaseAmount | cbc:PriceAmount | cac:TaxTotal[cac:TaxSubtotal]/cbc:TaxAmount'
        ' | cac:TaxSubtotal/cbc:TaxAmount | cbc:TaxableAmount | cbc:LineExtensionAmount | cbc:TaxExclusiveAmount'
        ' | cbc:TaxInclusiveAmount | cbc:AllowanceTotalAmount | cbc:ChargeTotalAmount | cbc:PrepaidAmount'
        ' | cbc:PayableRoundingAmount | cbc:PayableAmount',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R051]-All currencyID attributes must have the same value as the invoice currency code "
                "(BT-5), except for the invoice total VAT amount in accounting currency (BT-111).",
    )
    def PEPPOL_EN16931_R051(self, ev):
        return ev.attr('currencyID') in [ev.string_value(code) for code in ev.variables['documentCurrencyCode']]

    # Line level - invoice period

    @context(
        'ubl-invoice:Invoice[cac:InvoicePeriod/cbc:StartDate]/cac:InvoiceLine/cac:InvoicePeriod/cbc:StartDate'
        ' | ubl-creditnote:CreditNote[cac:InvoicePeriod/cbc:StartDate]/cac:CreditNoteLine/cac:InvoicePeriod'
        '/cbc:StartDate',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R110]-Start date of line period MUST be within invoice period.",
    )
    def PEPPOL_EN16931_R110(self, ev):
        return (
            ev.date(ev.only(ev.nodes('text()')))
            >= ev.date(ev.only(ev.nodes('../../../cac:InvoicePeriod/cbc:StartDate')))
        )

    @context(
        'ubl-invoice:Invoice[cac:InvoicePeriod/cbc:EndDate]/cac:InvoiceLine/cac:InvoicePeriod/cbc:EndDate'
        ' | ubl-creditnote:CreditNote[cac:InvoicePeriod/cbc:EndDate]/cac:CreditNoteLine/cac:InvoicePeriod/cbc:EndDate',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R111]-End date of line period MUST be within invoice period.",
    )
    def PEPPOL_EN16931_R111(self, ev):
        return (
            ev.date(ev.only(ev.nodes('text()')))
            <= ev.date(ev.only(ev.nodes('../../../cac:InvoicePeriod/cbc:EndDate')))
        )

    # Line level - line extension amount

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R120]-Invoice line net amount MUST equal (Invoiced quantity * (Item net price/item "
                "price base quantity) + Sum of invoice line charge amount - sum of invoice line allowance amount",
    )
    def PEPPOL_EN16931_R120(self, ev):
        def decimal_or_default(path, default):
            # if (<path>) then xs:decimal(<path>) else <default>
            values = ev.nodes(path)
            return ev.to_decimal(ev.only(values)) if values else Decimal(default)

        line_extension_amount = decimal_or_default('cbc:LineExtensionAmount', 0)
        quantity = decimal_or_default('cbc:InvoicedQuantity' if ev.nodes('/ubl-invoice:Invoice') else 'cbc:CreditedQuantity', 1)
        price_amount = decimal_or_default('cac:Price/cbc:PriceAmount', 0)
        base_quantity = decimal_or_default('cac:Price/cbc:BaseQuantity', 0) or Decimal(1)

        def allowance_charge_total(charge_indicator):
            # round(sum(cac:AllowanceCharge[normalize-space(cbc:ChargeIndicator) = '<charge_indicator>']/cbc:Amount/xs:decimal(.)) * 10 * 10) div 100
            return ev.xpath_round(ev.decimal_sum(
                amount
                for allowance_charge in ev.nodes('cac:AllowanceCharge')
                if ev.normalize_space(ev.only(ev.nodes('cbc:ChargeIndicator', allowance_charge))) == charge_indicator
                for amount in ev.nodes('cbc:Amount', allowance_charge)
            ), 2)

        expected_amount = (
            quantity * (price_amount / base_quantity)
            + allowance_charge_total('true')
            - allowance_charge_total('false')
        )
        return self._u_slack(ev, line_extension_amount, expected_amount, Decimal('0.02'))

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=TRANSACTION_RULES, message="[PEPPOL-EN16931-R121]-Base quantity MUST be a positive number above zero.",
    )
    def PEPPOL_EN16931_R121(self, ev):
        base_quantities = ev.nodes('cac:Price/cbc:BaseQuantity')
        return not base_quantities or ev.to_decimal(ev.only(base_quantities)) > 0

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=TRANSACTION_RULES, message="[PEPPOL-EN16931-R100]-Only one invoiced object is allowed pr line",
    )
    def PEPPOL_EN16931_R100(self, ev):
        return len(ev.nodes('cac:DocumentReference')) <= 1

    @context(
        'cac:InvoiceLine | cac:CreditNoteLine',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R101]-Element Document reference can only be used for Invoice line object",
    )
    def PEPPOL_EN16931_R101(self, ev):
        return not ev.nodes('cac:DocumentReference') or any(
            ev.string_value(code) == '130' for code in ev.nodes('cac:DocumentReference/cbc:DocumentTypeCode')
        )

    # Allowance (price level)

    @context(
        'cac:Price/cac:AllowanceCharge',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R044]-Charge on price level is NOT allowed. Only value 'false' allowed.",
    )
    def PEPPOL_EN16931_R044(self, ev):
        return ev.normalize_space(ev.only(ev.nodes('cbc:ChargeIndicator'))) == 'false'

    @context(
        'cac:Price/cac:AllowanceCharge',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R046]-Item net price MUST equal (Gross price - Allowance amount) when gross price is "
                "provided.",
    )
    def PEPPOL_EN16931_R046(self, ev):
        base_amounts = ev.nodes('cbc:BaseAmount')
        if not base_amounts:
            return True
        # xs:decimal(../cbc:PriceAmount) = xs:decimal(cbc:BaseAmount) - xs:decimal(cbc:Amount): false when an operand
        # is the empty sequence.
        price_amounts = ev.nodes('../cbc:PriceAmount')
        if not price_amounts:
            return False
        price_amount = ev.to_decimal(ev.only(price_amounts))
        base_amount = ev.to_decimal(ev.only(base_amounts))
        amounts = ev.nodes('cbc:Amount')
        return bool(amounts) and price_amount == base_amount - ev.to_decimal(ev.only(amounts))

    # Price

    @context(
        'cac:Price/cbc:BaseQuantity[@unitCode]',
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-EN16931-R130]-Unit code of price base quantity MUST be same as invoiced quantity.",
    )
    def PEPPOL_EN16931_R130(self, ev):
        # $hasQuantity
        has_quantity = bool(ev.nodes('../../cbc:InvoicedQuantity')) or bool(ev.nodes('../../cbc:CreditedQuantity'))
        # $quantity
        quantity = '../../cbc:InvoicedQuantity' if ev.nodes('/ubl-invoice:Invoice') else '../../cbc:CreditedQuantity'
        return not has_quantity or ev.attr('unitCode') in ev.nodes(f'{quantity}/@unitCode')

    # Validation of ICD

    @context(
        "cbc:EndpointID[@schemeID = '0088'] | cac:PartyIdentification/cbc:ID[@schemeID = '0088']"
        " | cbc:CompanyID[@schemeID = '0088']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R040]-GLN must have a valid format according to GS1 rules.",
    )
    def PEPPOL_COMMON_R040(self, ev):
        value = ev.normalize_space(ev.node)
        return bool(re.fullmatch(r'[0-9]+', value)) and self._u_gln(ev, value)

    @context(
        "cbc:EndpointID[@schemeID = '0192'] | cac:PartyIdentification/cbc:ID[@schemeID = '0192']"
        " | cbc:CompanyID[@schemeID = '0192']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R041]-Norwegian organization number MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R041(self, ev):
        value = ev.normalize_space(ev.node)
        return bool(re.fullmatch(r'[0-9]{9}', value)) and self._u_mod11(ev, value)

    @context(
        "cbc:EndpointID[@schemeID = '0184'] | cac:PartyIdentification/cbc:ID[@schemeID = '0184']"
        " | cbc:CompanyID[@schemeID = '0184']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R042]-Danish organization number (CVR) MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R042(self, ev):
        value = ev.string_value(ev.node)
        return (
            (len(value) == 10 and value[:2] == 'DK' and ev.only_digits(value[2:10]))
            or (len(value) == 8 and ev.only_digits(value[:8]))
        )

    @context(
        "cbc:EndpointID[@schemeID = '0096'] | cac:PartyIdentification/cbc:ID[@schemeID = '0096']"
        " | cbc:CompanyID[@schemeID = '0096']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R052]-Danish chamber of commerce number (P) MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R052(self, ev):
        value = ev.string_value(ev.node)
        return len(value) == 10 and ev.only_digits(value)

    @context(
        "cbc:EndpointID[@schemeID = '0198'] | cac:PartyIdentification/cbc:ID[@schemeID = '0198']"
        " | cbc:CompanyID[@schemeID = '0198']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R053]-Danish ERSTORG number (SE) MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R053(self, ev):
        value = ev.string_value(ev.node)
        return len(value) == 10 and value[:2] == 'DK' and ev.only_digits(value[2:10])

    @context(
        "cbc:EndpointID[@schemeID = '0208'] | cac:PartyIdentification/cbc:ID[@schemeID = '0208']"
        " | cbc:CompanyID[@schemeID = '0208']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R043]-Belgian enterprise number MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R043(self, ev):
        value = ev.normalize_space(ev.node)
        return bool(re.fullmatch(r'[0-9]{10}', value)) and self._u_mod97_0208(ev, value)

    @context(
        "cbc:EndpointID[@schemeID = '0201'] | cac:PartyIdentification/cbc:ID[@schemeID = '0201']"
        " | cbc:CompanyID[@schemeID = '0201']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R044]-IPA Code (Codice Univoco Unità Organizzativa) must be stated in the correct format",
    )
    def PEPPOL_COMMON_R044(self, ev):
        return self._u_checkCodiceIPA(ev, ev.normalize_space(ev.node))

    @context(
        "cbc:EndpointID[@schemeID = '0210'] | cac:PartyIdentification/cbc:ID[@schemeID = '0210']"
        " | cbc:CompanyID[@schemeID = '0210']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R045]-Tax Code (Codice Fiscale) must be stated in the correct format",
    )
    def PEPPOL_COMMON_R045(self, ev):
        return self._u_checkCF(ev, ev.normalize_space(ev.node))

    @context(
        "cbc:EndpointID[@schemeID = '9907']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R046]-Tax Code (Codice Fiscale) must be stated in the correct format",
    )
    def PEPPOL_COMMON_R046(self, ev):
        """ Context: cbc:EndpointID[@schemeID = '9907'] """
        return self._u_checkCF(ev, ev.normalize_space(ev.node))

    @context(
        "cbc:EndpointID[@schemeID = '0211'] | cac:PartyIdentification/cbc:ID[@schemeID = '0211']"
        " | cbc:CompanyID[@schemeID = '0211']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R047]-Italian VAT Code (Partita Iva) must be stated in the correct format",
    )
    def PEPPOL_COMMON_R047(self, ev):
        return self._u_checkPIVAseIT(ev, ev.normalize_space(ev.node))

    @context(
        "cbc:EndpointID[@schemeID = '0007'] | cac:PartyIdentification/cbc:ID[@schemeID = '0007']"
        " | cbc:CompanyID[@schemeID = '0007']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R049]-Swedish organization number MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R049(self, ev):
        # string-length(.) = 10 and string(number(.)) != 'NaN' and u:checkSEOrgnr(.): the number() and
        # matches(., '^\d+$') of u:checkSEOrgnr only accept values made of ASCII digits.
        value = ev.normalize_space(ev.node)
        return bool(re.fullmatch(r'[0-9]{10}', value)) and self._u_checkSEOrgnr(ev, value)

    @context(
        "cbc:EndpointID[@schemeID = '0151'] | cac:PartyIdentification/cbc:ID[@schemeID = '0151']"
        " | cbc:CompanyID[@schemeID = '0151']",
        pattern=TRANSACTION_RULES,
        message="[PEPPOL-COMMON-R050]-Australian Business Number (ABN) MUST be stated in the correct format.",
    )
    def PEPPOL_COMMON_R050(self, ev):
        value = ev.normalize_space(ev.node)
        return bool(re.fullmatch(r'[0-9]{11}', value)) and self._u_abn(ev, value)

    @context(
        "cbc:EndpointID[@schemeID = '0106'] | cac:PartyIdentification/cbc:ID[@schemeID = '0106']"
        " | cbc:CompanyID[@schemeID = '0106']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R054]-Dutch Chamber of Commerce (KVK) numbers (0106) MUST be stated in the correct "
                "format (12345678).",
    )
    def PEPPOL_COMMON_R054(self, ev):
        return bool(re.fullmatch(r'[0-9]{8}', ev.normalize_space(ev.node)))

    @context(
        "cbc:EndpointID[@schemeID = '0190'] | cac:PartyIdentification/cbc:ID[@schemeID = '0190']"
        " | cbc:CompanyID[@schemeID = '0190']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R055]-Dutch organization identification numbers (0190) MUST be stated in the correct "
                "format (12345678901234567890).",
    )
    def PEPPOL_COMMON_R055(self, ev):
        return bool(re.fullmatch(r'[0-9]{20}', ev.normalize_space(ev.node)))

    @context(
        "cbc:EndpointID[@schemeID = '9944'] | cac:PartyIdentification/cbc:ID[@schemeID = '9944']"
        " | cbc:CompanyID[@schemeID = '9944']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R056-1]-Dutch VAT numbers (9944) MUST be stated in the correct format (NL123456789B12).",
    )
    def PEPPOL_COMMON_R056_1(self, ev):
        return bool(re.fullmatch(r'NL[0-9]{9}B[0-9]{2}', ev.normalize_space(ev.node)))

    @context(
        'cac:PartyTaxScheme[count(cac:TaxScheme/cbc:ID) = 1'
        " and normalize-space(cac:TaxScheme/cbc:ID) = 'VAT']/cbc:CompanyID[starts-with(normalize-space(.), 'NL')]",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R056-2]-Dutch VAT numbers MUST have the format (NL123456789B12).",
    )
    def PEPPOL_COMMON_R056_2(self, ev):
        return bool(re.fullmatch(r'NL[0-9]{9}B[0-9]{2}', ev.normalize_space(ev.node)))

    @context(
        "cbc:EndpointID[@schemeID = '0217'] | cac:PartyIdentification/cbc:ID[@schemeID = '0217']"
        " | cbc:CompanyID[@schemeID = '0217']",
        pattern=TRANSACTION_RULES, flag=WARNING,
        message="[PEPPOL-COMMON-R057]-Dutch Chamber of Commerce Establishment numbers (0217) MUST be stated in the "
                "correct format (123456789012).",
    )
    def PEPPOL_COMMON_R057(self, ev):
        return bool(re.fullmatch(r'[0-9]{12}', ev.normalize_space(ev.node)))

    # -----------------------------------------------------------------------------------------------------------------
    # National rules: one pattern per country (two for Greece).
    # -----------------------------------------------------------------------------------------------------------------

    def _strings(self, ev, node, path):
        """ The string values of <node>/<path>, for the general comparisons <path> = 'value' """
        return {ev.string_value(element) for element in ev.nodes(path, node)}

    def _has_content(self, ev, node, path):
        """ <path>[boolean(normalize-space(.))] """
        return any(ev.normalize_space(element) for element in ev.nodes(path, node))

    def _tax_schemes(self, ev, party, scheme):
        """ cac:PartyTaxScheme[normalize-space(cac:TaxScheme/cbc:ID) = <scheme>] """
        return [
            party_tax_scheme
            for party_tax_scheme in ev.nodes('cac:PartyTaxScheme', party)
            if ev.normalize_space(ev.only(ev.nodes('cac:TaxScheme/cbc:ID', party_tax_scheme))) == scheme
        ]

    def _vat_tax_schemes(self, ev, party):
        """ cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT'] """
        return [
            party_tax_scheme
            for party_tax_scheme in ev.nodes('cac:PartyTaxScheme', party)
            if 'VAT' in self._strings(ev, party_tax_scheme, 'cac:TaxScheme/cbc:ID')
        ]

    def _has_swedish_vat(self, ev, party):
        """ cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT']/substring(cbc:CompanyID, 1, 2) = 'SE' """
        return any(
            ev.string_value(ev.only(ev.nodes('cbc:CompanyID', party_tax_scheme)))[:2] == 'SE'
            for party_tax_scheme in self._vat_tax_schemes(ev, party)
        )

    def _documents(self, ev, node, description):
        """ cac:AdditionalDocumentReference[cbc:DocumentDescription = <description>] """
        return [
            document
            for document in ev.nodes('cac:AdditionalDocumentReference', node)
            if description in self._strings(ev, document, 'cbc:DocumentDescription')
        ]

    # -------------------------------------------------------------------------
    # Norway
    # -------------------------------------------------------------------------

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'NO']",
        pattern=NORWAY, flag=WARNING,
        message='[NO-R-002]-For Norwegian suppliers, most invoice issuers are required to append '
                '"Foretaksregisteret" to their invoice. "Dersom selger er aksjeselskap, allmennaksjeselskap eller '
                'filial av utenlandsk selskap skal også ordet «Foretaksregisteret» fremgå av salgsdokumentet, jf. '
                'foretaksregisterloven § 10-2."',
    )
    def NO_R_002(self, ev):
        return ev.normalize_space(ev.only([
            company_id
            for party_tax_scheme in self._tax_schemes(ev, ev.node, 'TAX')
            for company_id in ev.nodes('cbc:CompanyID', party_tax_scheme)
        ])) == 'Foretaksregisteret'

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'NO']",
        pattern=NORWAY,
        message="[NO-R-001]-For Norwegian suppliers, a VAT number MUST be the country code prefix NO followed by a "
                "valid Norwegian organization number (nine numbers) followed by the letters MVA.",
    )
    def NO_R_001(self, ev):
        # cac:PartyTaxScheme[normalize-space(cac:TaxScheme/cbc:ID) = 'VAT']/substring(cbc:CompanyID, ...): one string
        # per VAT scheme.
        vat_numbers = [
            ev.string_value(ev.only(ev.nodes('cbc:CompanyID', party_tax_scheme)))
            for party_tax_scheme in self._tax_schemes(ev, ev.node, 'VAT')
        ]
        if not any(vat_number[:2] == 'NO' for vat_number in vat_numbers):
            return True
        # matches() and u:mod11() raise an error when there are several VAT schemes.
        vat_number = ev.only(vat_numbers)
        return bool(re.fullmatch(r'[0-9]{9}MVA', vat_number[2:])) and self._u_mod11(ev, vat_number[2:11])

    # -------------------------------------------------------------------------
    # Denmark
    # -------------------------------------------------------------------------

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'] | ubl-invoice:Invoice[$DKSupplierCountry = 'DK']",
        pattern=DENMARK, message="[DK-R-002]-Danish suppliers MUST provide legal entity (CVR-number)",
    )
    def DK_R_002(self, ev):
        company_id = ev.only(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID/text()'))
        return bool(ev.normalize_space(company_id))

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'] | ubl-invoice:Invoice[$DKSupplierCountry = 'DK']",
        pattern=DENMARK,
        message='[DK-R-014]-For Danish Suppliers it is mandatory to specify schemeID as "0184" (DK CVR-number) when '
                'PartyLegalEntity/CompanyID is used for AccountingSupplierParty',
    )
    def DK_R_014(self, ev):
        company_id = 'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID'
        return not (
            bool(ev.nodes(company_id))
            and ev.normalize_space(ev.only(ev.nodes(f'{company_id}/@schemeID'))) != '0184'
        )

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'] | ubl-invoice:Invoice[$DKSupplierCountry = 'DK']",
        pattern=DENMARK,
        message="[DK-R-016]-For Danish Suppliers, a Credit note cannot have a negative total (PayableAmount)",
    )
    def DK_R_016(self, ev):
        return not (
            bool(ev.nodes('/ubl-creditnote:CreditNote'))
            and ev.variables['DKCustomerCountry'] == 'DK'
            and ev.number(ev.only(ev.nodes('cac:LegalMonetaryTotal/cbc:PayableAmount/text()'))) < 0
        )

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification"
        " | ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification"
        " | ubl-invoice:Invoice[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification"
        " | ubl-invoice:Invoice[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification",
        pattern=DENMARK,
        message="[DK-R-013]-For Danish Suppliers it is mandatory to use schemeID when PartyIdentification/ID is used "
                "for AccountingCustomerParty or AccountingSupplierParty",
    )
    def DK_R_013(self, ev):
        return not (bool(ev.nodes('cbc:ID')) and not ev.normalize_space(ev.only(ev.nodes('cbc:ID/@schemeID'))))

    def _dk_payment_id_prefix(self, ev):
        """ substring(cbc:PaymentID, 1, 3) """
        return ev.string_value(ev.only(ev.nodes('cbc:PaymentID', ev.node)))[:3]

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message="[DK-R-005]-For Danish suppliers the following Payment means codes are allowed: 1, 10, 31, 42, 48, "
                "49, 50, 58, 59, 93 and 97",
    )
    def DK_R_005(self, ev):
        # contains(' 1 10 31 42 48 49 50 58 59 93 97 ', concat(' ', cbc:PaymentMeansCode, ' '))
        code = ev.string_value(ev.only(ev.nodes('cbc:PaymentMeansCode')))
        return f' {code} ' in ' 1 10 31 42 48 49 50 58 59 93 97 '

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message="[DK-R-006]-For Danish suppliers bank account and registration account is mandatory if payment means "
                "is 31 or 42",
    )
    def DK_R_006(self, ev):
        codes = self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
        return not (
            ('31' in codes or '42' in codes)
            and not (
                bool(ev.normalize_space(ev.only(ev.nodes('cac:PayeeFinancialAccount/cbc:ID/text()'))))
                and bool(ev.normalize_space(
                    ev.only(ev.nodes('cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID/text()')),
                ))
            )
        )

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message="[DK-R-007]-For Danish suppliers PaymentMandate/ID and PayerFinancialAccount/ID are mandatory when "
                "payment means is 49",
    )
    def DK_R_007(self, ev):
        return not (
            '49' in self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
            and not (
                bool(ev.normalize_space(ev.only(ev.nodes('cac:PaymentMandate/cbc:ID/text()'))))
                and bool(ev.normalize_space(ev.only(ev.nodes('cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID/text()'))))
            )
        )

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message="[DK-R-008]-For Danish Suppliers PaymentID is mandatory and MUST start with 01#, 04# or 15# "
                "(kortartkode), and PayeeFinancialAccount/ID (Giro kontonummer) is mandatory and must be 7 or 8 "
                "numerical characters long, when payment means equals 50 (Giro)",
    )
    def DK_R_008(self, ev):
        return not (
            '50' in self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
            and not (
                self._dk_payment_id_prefix(ev) in ('01#', '04#', '15#')
                and re.fullmatch(
                    r'[0-9]{7,8}', ev.string_value(ev.only(ev.nodes('cac:PayeeFinancialAccount/cbc:ID'))),
                )
            )
        )

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message='[DK-R-009]-For Danish Suppliers if the PaymentID is prefixed with 04# or 15# the 16 digits '
                'instruction Id must be added to the PaymentID eg. "04#1234567890123456" when Payment means equals '
                '50 (Giro)',
    )
    def DK_R_009(self, ev):
        return not (
            '50' in self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
            and self._dk_payment_id_prefix(ev) in ('04#', '15#')
            and len(ev.string_value(ev.only(ev.nodes('cbc:PaymentID')))) != 19
        )

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message="[DK-R-010]-For Danish Suppliers using PaymentMeansCode 93, PaymentID is mandatory. The first three "
                "characters of the PaymentID MUST be 71#, 73# or 75# (kortartskode), and PayeeFinancialAccount/ID "
                "MUST be exactly 8 characters long.",
    )
    def DK_R_010(self, ev):
        return not (
            '93' in self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
            and not (
                self._dk_payment_id_prefix(ev) in ('71#', '73#', '75#')
                and len(ev.only(ev.nodes('cac:PayeeFinancialAccount/cbc:ID/text()')) or '') == 8
            )
        )

    @context(
        "ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:PaymentMeans",
        pattern=DENMARK,
        message='[DK-R-011]-For Danish Suppliers if the PaymentID is prefixed with 71# or 75# the 15-16 digits '
                'instruction Id must be added to the PaymentID eg. "71#1234567890123456" when payment Method equals '
                '93 (FIK)',
    )
    def DK_R_011(self, ev):
        return not (
            '93' in self._strings(ev, ev.node, 'cbc:PaymentMeansCode')
            and self._dk_payment_id_prefix(ev) in ('71#', '75#')
            and len(ev.string_value(ev.only(ev.nodes('cbc:PaymentID')))) not in (18, 19)
        )

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingCustomerParty/cac:Party"
        " | ubl-invoice:Invoice[$DKSupplierCountry = 'DK'"
        " and $DKCustomerCountry = 'DK']/cac:AccountingCustomerParty/cac:Party",
        pattern=DENMARK,
        message='[DK-R-017]-For Danish Customers it is mandatory to specify schemeID as "0184" (DK CVR-number) when '
                'PartyLegalEntity/CompanyID is used for AccountingCustomerParty',
    )
    def DK_R_017(self, ev):
        return not (
            bool(ev.nodes('cac:PartyLegalEntity/cbc:CompanyID'))
            and ev.normalize_space(ev.only(ev.nodes('cac:PartyLegalEntity/cbc:CompanyID/@schemeID'))) != '0184'
        )

    @context(
        "ubl-creditnote:CreditNote[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:CreditNoteLine"
        " | ubl-invoice:Invoice[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']/cac:InvoiceLine",
        pattern=DENMARK,
        message="[DK-R-003]-If ItemClassification is provided from Danish suppliers, UNSPSC version 19.05.01 or "
                "26.08.01 should be used.",
    )
    def DK_R_003(self, ev):
        code = 'cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode'
        return not (
            'TST' in ev.nodes(f'{code}/@listID')
            and not any(
                version in ('19.05.01', '19.0501', '26.08.01', '26.0801') for version in ev.nodes(f'{code}/@listVersionID')
            )
        )

    @context(
        "cac:AllowanceCharge[$DKSupplierCountry = 'DK' and $DKCustomerCountry = 'DK']",
        pattern=DENMARK,
        message='[DK-R-004]-When specifying non-VAT Taxes for Danish customers, Danish suppliers MUST use the '
                'AllowanceChargeReasonCode="ZZZ" and MUST be specified in AllowanceChargeReason; Either as the '
                '4-digit Tax category or must include a #, but the # is not allowed as first and last character',
    )
    def DK_R_004(self, ev):
        if 'ZZZ' not in self._strings(ev, ev.node, 'cbc:AllowanceChargeReasonCode'):
            return True
        # Either the 4-digit tax category...
        if len(ev.normalize_space(ev.only(ev.nodes('cbc:AllowanceChargeReason/text()')))) == 4:
            reason_number = ev.number(ev.only(ev.nodes('cbc:AllowanceChargeReason')))
            if 0 <= reason_number <= 9999:
                return True
        # ... or a text including a #, but not as first or last character.
        reasons = ev.nodes('cbc:AllowanceChargeReason')
        if not reasons:
            return False
        reason = ev.string_value(ev.only(reasons))
        return '#' in reason and not reason.startswith('#') and not reason.endswith('#')

    # -------------------------------------------------------------------------
    # Italy
    # -------------------------------------------------------------------------

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'IT']/cac:PartyTaxScheme[count(cac:TaxScheme"
        "/cbc:ID) <= 1 and normalize-space(cac:TaxScheme/cbc:ID) != 'VAT']",
        pattern=ITALY,
        message="[IT-R-001]-BT-32 (Seller tax registration identifier) - For Italian suppliers BT-32 minimum length "
                "11 and maximum length shall be 16. Per i fornitori italiani il BT-32 deve avere una lunghezza tra "
                "11 e 16 caratteri",
    )
    def IT_R_001(self, ev):
        return bool(re.fullmatch(r'[A-Z0-9]{11,16}', ev.normalize_space(ev.only(ev.nodes('cbc:CompanyID')))))

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'IT']",
        pattern=ITALY,
        message="[IT-R-002]-BT-35 (Seller address line 1) - Italian suppliers MUST provide the postal address line 1 "
                "- I fornitori italiani devono indicare l'indirizzo postale.",
    )
    def IT_R_002(self, ev):
        return bool(ev.nodes('cac:PostalAddress/cbc:StreetName'))

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'IT']",
        pattern=ITALY,
        message="[IT-R-003]-BT-37 (Seller city) - Italian suppliers MUST provide the postal address city - I "
                "fornitori italiani devono indicare la città di residenza.",
    )
    def IT_R_003(self, ev):
        return bool(ev.nodes('cac:PostalAddress/cbc:CityName'))

    @context(
        "cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'IT']",
        pattern=ITALY,
        message="[IT-R-004]-BT-38 (Seller post code) - Italian suppliers MUST provide the postal address post code - "
                "I fornitori italiani devono indicare il CAP di residenza.",
    )
    def IT_R_004(self, ev):
        return bool(ev.nodes('cac:PostalAddress/cbc:PostalZone'))

    # -------------------------------------------------------------------------
    # Sweden
    # -------------------------------------------------------------------------

    def _vat_company_id(self, ev, party):
        """ cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT']/cbc:CompanyID, where XPath 2.0 expects at most one item """
        return ev.only([
            company_id
            for party_tax_scheme in self._vat_tax_schemes(ev, party)
            for company_id in ev.nodes('cbc:CompanyID', party_tax_scheme)
        ])

    @context(
        '//cac:AccountingSupplierParty/cac:Party[$swedishSupplierWithSwedishVAT'
        " and cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE'"
        " and cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT' and substring(cbc:CompanyID, 1, 2) = 'SE']]",
        pattern=SWEDEN,
        message="[SE-R-001]-For Swedish suppliers, Swedish VAT-numbers must consist of 14 characters.",
    )
    def SE_R_001(self, ev):
        return len(ev.normalize_space(self._vat_company_id(ev, ev.node))) == 14

    @context(
        '//cac:AccountingSupplierParty/cac:Party[$swedishSupplierWithSwedishVAT'
        " and cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE'"
        " and cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT' and substring(cbc:CompanyID, 1, 2) = 'SE']]",
        pattern=SWEDEN,
        message="[SE-R-002]-For Swedish suppliers, the Swedish VAT-numbers must have the trailing 12 characters in "
                "numeric form",
    )
    def SE_R_002(self, ev):
        return not math.isnan(ev.number(ev.string_value(self._vat_company_id(ev, ev.node))[2:14]))

    @context(
        '//cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity[../cac:PostalAddress/cac:Country'
        "/cbc:IdentificationCode = 'SE' and cbc:CompanyID]",
        pattern=SWEDEN, message="[SE-R-003]-Swedish organisation numbers should be numeric.",
    )
    def SE_R_003(self, ev):
        return not math.isnan(ev.number(ev.only(ev.nodes('cbc:CompanyID'))))

    @context(
        '//cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity[../cac:PostalAddress/cac:Country'
        "/cbc:IdentificationCode = 'SE' and cbc:CompanyID]",
        pattern=SWEDEN,
        message="[SE-R-004]-Swedish organisation numbers consist of 10 characters.",
    )
    def SE_R_004(self, ev):
        return len(ev.normalize_space(ev.only(ev.nodes('cbc:CompanyID')))) == 10

    @context(
        '//cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity[../cac:PostalAddress/cac:Country'
        "/cbc:IdentificationCode = 'SE' and cbc:CompanyID]",
        pattern=SWEDEN,
        message="[SE-R-013]-The last digit of a Swedish organization number must be valid according to the Luhn "
                "algorithm.",
    )
    def SE_R_013(self, ev):
        return self._u_checkSEOrgnr(ev, ev.normalize_space(ev.only(ev.nodes('cbc:CompanyID'))))

    @context(
        "//cac:AccountingSupplierParty/cac:Party[cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'SE'"
        ' and cac:PartyLegalEntity/cbc:CompanyID]/cac:PartyTaxScheme[count(cac:TaxScheme/cbc:ID) <= 1'
        ' and normalize-space(translate(cac:TaxScheme'
        "/cbc:ID, 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')) != 'VAT']/cbc:CompanyID",
        pattern=SWEDEN,
        message="[SE-R-005]-For Swedish suppliers, when using Seller tax registration identifier, 'Godkänd för "
                "F-skatt' must be stated",
    )
    def SE_R_005(self, ev):
        return ev.normalize_space(ev.string_value(ev.node).upper()) == 'GODKÄND FÖR F-SKATT'

    @context(
        "//cac:TaxCategory[$swedishSupplierWithSwedishVAT and cbc:ID = 'S']"
        " | //cac:ClassifiedTaxCategory[$swedishSupplierWithSwedishVAT and cbc:ID = 'S']",
        pattern=SWEDEN,
        message="[SE-R-006]-For Swedish suppliers, only standard VAT rate of 6, 12 or 25 are used",
    )
    def SE_R_006(self, ev):
        return ev.number(ev.only(ev.nodes('cbc:Percent'))) in (25, 12, 6)

    @context(
        '//cac:PaymentMeans[$swedishSupplier and count(cbc:PaymentMeansCode) <= 1'
        " and normalize-space(cbc:PaymentMeansCode) = '30'"
        ' and count(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) <= 1'
        " and normalize-space(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) = 'SE:PLUSGIRO']"
        '/cac:PayeeFinancialAccount/cbc:ID',
        pattern=SWEDEN, flag=WARNING,
        message="[SE-R-007]-For Swedish suppliers using Plusgiro, the Account ID must be numeric",
    )
    def SE_R_007(self, ev):
        return not math.isnan(ev.number(ev.normalize_space(ev.node)))

    @context(
        '//cac:PaymentMeans[$swedishSupplier and count(cbc:PaymentMeansCode) <= 1'
        " and normalize-space(cbc:PaymentMeansCode) = '30'"
        ' and count(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) <= 1'
        " and normalize-space(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) = 'SE:PLUSGIRO']"
        '/cac:PayeeFinancialAccount/cbc:ID',
        pattern=SWEDEN, flag=WARNING,
        message="[SE-R-010]-For Swedish suppliers using Plusgiro, the Account ID must have 2-8 characters",
    )
    def SE_R_010(self, ev):
        return 2 <= len(ev.normalize_space(ev.node)) <= 8

    @context(
        '//cac:PaymentMeans[$swedishSupplier and count(cbc:PaymentMeansCode) <= 1'
        " and normalize-space(cbc:PaymentMeansCode) = '30'"
        ' and count(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) <= 1'
        " and normalize-space(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) = 'SE:BANKGIRO']"
        '/cac:PayeeFinancialAccount/cbc:ID',
        pattern=SWEDEN, flag=WARNING,
        message="[SE-R-008]-For Swedish suppliers using Bankgiro, the Account ID must be numeric",
    )
    def SE_R_008(self, ev):
        return not math.isnan(ev.number(ev.normalize_space(ev.node)))

    @context(
        '//cac:PaymentMeans[$swedishSupplier and count(cbc:PaymentMeansCode) <= 1'
        " and normalize-space(cbc:PaymentMeansCode) = '30'"
        ' and count(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) <= 1'
        " and normalize-space(cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID) = 'SE:BANKGIRO']"
        '/cac:PayeeFinancialAccount/cbc:ID',
        pattern=SWEDEN, flag=WARNING,
        message="[SE-R-009]-For Swedish suppliers using Bankgiro, the Account ID must have 7-8 characters",
    )
    def SE_R_009(self, ev):
        return len(ev.normalize_space(ev.node)) in (7, 8)

    @context(
        "//cac:PaymentMeans[$swedishSupplier and (cbc:PaymentMeansCode = '50' or cbc:PaymentMeansCode = '56')]",
        pattern=SWEDEN, flag=WARNING,
        message="[SE-R-011]-For Swedish suppliers using Swedish Bankgiro or Plusgiro, the proper way to indicate "
                "this is to use Code 30 for PaymentMeans and FinancialInstitutionBranch ID with code SE:BANKGIRO or "
                "SE:PLUSGIRO",
    )
    def SE_R_011(self, ev):
        return False

    @context(
        "//cac:PaymentMeans[$swedishSupplier and $swedishCustomer and (cbc:PaymentMeansCode = '31')]",
        pattern=SWEDEN, flag=WARNING,
        message='[SE-R-012]-For domestic transactions between Swedish trading partners, credit transfer should be '
                'indicated by PaymentMeansCode="30"',
    )
    def SE_R_012(self, ev):
        return False

    # -------------------------------------------------------------------------
    # Greece: sender rules
    # -------------------------------------------------------------------------

    def _greek_id_segments(self, ev):
        """ $IdSegments: tokenize(., '\\|') """
        return ev.tokenize(ev.string_value(ev.node), r'\|')

    def _is_valid_greek_vat(self, ev, party):
        """ count(cac:PartyTaxScheme[normalize-space(cac:TaxScheme/cbc:ID) = 'VAT']/cbc:CompanyID)=1 and
        substring(<that CompanyID>,1,2) = 'EL' and u:TinVerification(substring(<that CompanyID>,3))
        """
        company_ids = [
            company_id
            for party_tax_scheme in self._tax_schemes(ev, party, 'VAT')
            for company_id in ev.nodes('cbc:CompanyID', party_tax_scheme)
        ]
        if len(company_ids) != 1:
            return False
        company_id = ev.string_value(company_ids[0])
        return company_id[:2] == 'EL' and self._u_TinVerification(ev, company_id[2:])

    def _is_greek_vat_number(self, ev, value):
        """ <value> = /*/<party>/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID = 'VAT']/substring(cbc:CompanyID, 3, 9),
        for the parties cac:AccountingSupplierParty/cac:Party and cac:TaxRepresentativeParty
        """
        return any(
            value == ev.string_value(ev.only(ev.nodes('cbc:CompanyID', party_tax_scheme)))[2:11]
            for party_path in ('cac:AccountingSupplierParty/cac:Party', 'cac:TaxRepresentativeParty')
            for party in ev.nodes(party_path, ev.root)
            for party_tax_scheme in self._vat_tax_schemes(ev, party)
        )

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-1]- When the Supplier is Greek, the Invoice Id should consist of 6 segments",
    )
    def GR_R_001_1(self, ev):
        return len(self._greek_id_segments(ev)) == 6

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-2]-When the Supplier is Greek, the Invoice Id first segment must be a valid TIN Number "
                "and match either the Supplier's or the Tax Representative's Tin Number",
    )
    def GR_R_001_2(self, ev):
        segments = self._greek_id_segments(ev)
        return (
            bool(segments)
            and len(ev.normalize_space(segments[0])) == 9
            and self._u_TinVerification(ev, segments[0])
            and self._is_greek_vat_number(ev, segments[0])
        )

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-3]-When the Supplier is Greek, the Invoice Id second segment must be a valid Date that "
                "matches the invoice Issue Date",
    )
    def GR_R_001_3(self, ev):
        segments = self._greek_id_segments(ev)
        if len(segments) < 2 or not ev.normalize_space(segments[1]) or not GREEK_DATE_RE.match(segments[1]):
            return False
        # The day, month and year of the segment ($tokenizedIdDate) are the ones of the issue date
        # ($tokenizedUblIssueDate: year, month, day).
        id_date = ev.tokenize(segments[1], '/')
        issue_date = ev.variables['tokenizedUblIssueDate']
        return all(
            len(id_date) > id_index and len(issue_date) > date_index and id_date[id_index] == issue_date[date_index]
            for id_index, date_index in ((0, 2), (1, 1), (2, 0))
        )

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-4]-When Supplier is Greek, the Invoice Id third segment must be a positive integer",
    )
    def GR_R_001_4(self, ev):
        segments = self._greek_id_segments(ev)
        if len(segments) < 3 or not ev.normalize_space(segments[2]) or math.isnan(ev.number(segments[2])):
            return False
        return ev.to_integer(segments[2]) >= 0

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-5]-When Supplier is Greek, the Invoice Id in the fourth segment must be a valid greek "
                "document type",
    )
    def GR_R_001_5(self, ev):
        segments = self._greek_id_segments(ev)
        return len(segments) >= 4 and bool(ev.normalize_space(segments[3])) and segments[3] in GREEK_DOCUMENT_TYPES

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-6]-When Supplier is Greek, the Invoice Id fifth segment must not be empty",
    )
    def GR_R_001_6(self, ev):
        segments = self._greek_id_segments(ev)
        return len(segments) >= 5 and bool(segments[4])

    @context(
        '/ubl-invoice:Invoice/cbc:ID[$isGreekSender] | /ubl-creditnote:CreditNote/cbc:ID[$isGreekSender]',
        pattern=GREECE_SENDER,
        message="[GR-R-001-7]-When Supplier is Greek, the Invoice Id sixth segment must not be empty",
    )
    def GR_R_001_7(self, ev):
        segments = self._greek_id_segments(ev)
        return len(segments) >= 6 and bool(segments[5])

    @context(
        'cac:AccountingSupplierParty[$isGreekSender]/cac:Party',
        pattern=GREECE_SENDER,
        message="[GR-R-002]-Greek Suppliers must provide their full name as they are registered in the Greek "
                "Business Registry (G.E.MH.) as a legal entity or in the Tax Registry as a natural person",
    )
    def GR_R_002(self, ev):
        return bool(ev.string_value(ev.only(ev.nodes('cac:PartyName/cbc:Name'))))

    @context(
        'cac:AccountingSupplierParty[$isGreekSender]/cac:Party',
        pattern=GREECE_SENDER, flag=WARNING,
        message="[GR-S-011]-Greek suppliers must provide their Seller Tax Registration Number, prefixed by the "
                "country code",
    )
    def GR_S_011(self, ev):
        return self._is_valid_greek_vat(ev, ev.node)

    @context(
        'cac:AccountingSupplierParty[$isGreekSender]/cac:Party/cac:PartyTaxScheme[count(cac:TaxScheme'
        "/cbc:ID) <= 1 and normalize-space(cac:TaxScheme/cbc:ID) = 'VAT']/cbc:CompanyID",
        pattern=GREECE_SENDER,
        message="[GR-R-003]-For the Greek Suppliers, the VAT must start with 'EL' and must be a valid TIN number",
    )
    def GR_R_003(self, ev):
        company_id = ev.string_value(ev.node)
        return company_id[:2] == 'EL' and self._u_TinVerification(ev, company_id[2:])

    @context(
        '/ubl-invoice:Invoice[$isGreekSender and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'
        "/cac:Country/cbc:IdentificationCode = 'GR')]"
        ' | /ubl-creditnote:CreditNote[$isGreekSender'
        " and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'GR')]",
        pattern=GREECE_SENDER,
        message="[GR-R-004-1]- When Supplier is Greek, there must be one MARK Number",
    )
    def GR_R_004_1(self, ev):
        return len(self._documents(ev, ev.node, '##M.AR.K##')) == 1

    @context(
        '/ubl-invoice:Invoice[$isGreekSender and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'
        "/cac:Country/cbc:IdentificationCode = 'GR')]"
        ' | /ubl-creditnote:CreditNote[$isGreekSender'
        " and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'GR')]",
        pattern=GREECE_SENDER, flag=WARNING,
        message="[GR-S-008-1]-When Supplier is Greek, there should be one invoice url",
    )
    def GR_S_008_1(self, ev):
        return len(self._documents(ev, ev.node, '##INVOICE|URL##')) == 1

    @context(
        '/ubl-invoice:Invoice[$isGreekSender and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'
        "/cac:Country/cbc:IdentificationCode = 'GR')]"
        ' | /ubl-creditnote:CreditNote[$isGreekSender'
        " and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode = 'GR')]",
        pattern=GREECE_SENDER,
        message="[GR-R-008-2]-When Supplier is Greek, there should be no more than one invoice url",
    )
    def GR_R_008_2(self, ev):
        return len(self._documents(ev, ev.node, '##INVOICE|URL##')) in (0, 1)

    @context(
        'cac:AdditionalDocumentReference[$isGreekSender'
        ' and (/*/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country'
        "/cbc:IdentificationCode = 'GR') and cbc:DocumentDescription = '##M.AR.K##']/cbc:ID",
        pattern=GREECE_SENDER,
        message="[GR-R-004-2]-When Supplier is Greek, the MARK Number must be a positive integer",
    )
    def GR_R_004_2(self, ev):
        return bool(re.match(r'[1-9]', ev.string_value(ev.node)))

    @context(
        "cac:AdditionalDocumentReference[$isGreekSender and cbc:DocumentDescription = '##INVOICE|URL##']",
        pattern=GREECE_SENDER,
        message="[GR-R-008-3]-When Supplier is Greek and the INVOICE URL Document reference exists, the External "
                "Reference URI should be present",
    )
    def GR_R_008_3(self, ev):
        return bool(ev.normalize_space(ev.only(ev.nodes('cac:Attachment/cac:ExternalReference/cbc:URI'))))

    @context(
        'cac:AccountingCustomerParty[$isGreekSender]/cac:Party',
        pattern=GREECE_SENDER,
        message="[GR-R-005]-Greek Suppliers must provide the full name of the buyer",
    )
    def GR_R_005(self, ev):
        return bool(ev.string_value(ev.only(ev.nodes('cac:PartyName/cbc:Name'))))

    @context(
        "cac:AccountingSupplierParty/cac:Party[$accountingSupplierCountry = 'GR'"
        " or $accountingSupplierCountry = 'EL']/cbc:EndpointID",
        pattern=GREECE_SENDER,
        message="[GR-R-009]-Greek suppliers that send an invoice through the PEPPOL network must use a correct TIN "
                "number as an electronic address according to PEPPOL Electronic Address Identifier scheme (schemeID "
                "9933).",
    )
    def GR_R_009(self, ev):
        return ev.attr('schemeID') == '9933' and self._u_TinVerification(ev, ev.string_value(ev.node))

    # -------------------------------------------------------------------------
    # Greece: Greek sender and Greek receiver rules
    # -------------------------------------------------------------------------

    @context(
        'cac:AccountingCustomerParty[$isGreekSenderandReceiver]/cac:Party',
        pattern=GREECE_SENDER_AND_RECEIVER,
        message="[GR-R-006]-Greek Suppliers must provide the VAT number of the buyer, if the buyer is Greek",
    )
    def GR_R_006(self, ev):
        return self._is_valid_greek_vat(ev, ev.node)

    @context(
        'cac:AccountingCustomerParty[$isGreekSenderandReceiver]/cac:Party/cbc:EndpointID',
        pattern=GREECE_SENDER_AND_RECEIVER,
        message="[GR-R-010]-Greek Suppliers that send an invoice through the PEPPOL network to a greek buyer must "
                "use a correct TIN number as an electronic address according to PEPPOL Electronic Address Identifier "
                "scheme (SchemeID 9933)",
    )
    def GR_R_010(self, ev):
        return ev.attr('schemeID') == '9933' and self._u_TinVerification(ev, ev.string_value(ev.node))

    # -------------------------------------------------------------------------
    # Iceland
    # -------------------------------------------------------------------------

    def _is_valid_icelandic_account(self, ev, node, payment_means_code):
        """ exists(cac:PaymentMeans[cbc:PaymentMeansCode = <code>]/cac:PayeeFinancialAccount/cbc:ID)
        and string-length(normalize-space(<that ID>)) = 12
        or not(exists(cac:PaymentMeans[cbc:PaymentMeansCode = <code>]))
        """
        payment_means = [
            payment_means
            for payment_means in ev.nodes('cac:PaymentMeans', node)
            if payment_means_code in self._strings(ev, payment_means, 'cbc:PaymentMeansCode')
        ]
        if not payment_means:
            return True
        account_ids = [
            account_id
            for means in payment_means
            for account_id in ev.nodes('cac:PayeeFinancialAccount/cbc:ID', means)
        ]
        return bool(account_ids) and len(ev.normalize_space(ev.only(account_ids))) == 12

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND, flag=WARNING,
        message="[IS-R-001]-If seller is icelandic then invoice type should be 380 or 381 — Ef seljandi er íslenskur "
                "þá ætti gerð reiknings (BT-3) að vera sölureikningur (380) eða kreditreikningur (381).",
    )
    def IS_R_001(self, ev):
        # A code without space in ' 380 381 '.
        return (
            ev.normalize_space(ev.only(ev.nodes('cbc:InvoiceTypeCode'))) in ('380', '381')
            or ev.normalize_space(ev.only(ev.nodes('cbc:CreditNoteTypeCode'))) in ('380', '381')
        )

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-002]-If seller is icelandic then it shall contain sellers legal id — Ef seljandi er íslenskur "
                "þá skal reikningur innihalda íslenska kennitölu seljanda (BT-30).",
    )
    def IS_R_002(self, ev):
        return '0196' in ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID/@schemeID')

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-003]-If seller is icelandic then it shall contain his address with street name and zip code — "
                "Ef seljandi er íslenskur þá skal heimilisfang seljanda innihalda götuheiti og póstnúmer (BT-35 og "
                "BT-38).",
    )
    def IS_R_003(self, ev):
        return (
            bool(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:StreetName'))
            and bool(ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PostalZone'))
        )

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-006]-If seller is icelandic and payment means code is 9 then a 12 digit account id must exist "
                "— Ef seljandi er íslenskur og greiðslumáti (BT-81) er krafa (kóti 9) þá skal koma fram 12 stafa "
                "númer (bankanúmer, höfuðbók 66 og reikningsnúmer) (BT-84)",
    )
    def IS_R_006(self, ev):
        return self._is_valid_icelandic_account(ev, ev.node, '9')

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-007]-If seller is icelandic and payment means code is 42 then a 12 digit account id must "
                "exist — Ef seljandi er íslenskur og greiðslumáti (BT-81) er millifærsla (kóti 42) þá skal koma fram "
                "12 stafa reikningnúmer (BT-84)",
    )
    def IS_R_007(self, ev):
        return self._is_valid_icelandic_account(ev, ev.node, '42')

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-008]-If seller is icelandic and invoice contains supporting description EINDAGI then the id "
                "form must be YYYY-MM-DD — Ef seljandi er íslenskur þá skal eindagi (BT-122, DocumentDescription = "
                "EINDAGI) vera á forminu YYYY-MM-DD.",
    )
    def IS_R_008(self, ev):
        documents = self._documents(ev, ev.node, 'EINDAGI')
        if not documents:
            return True
        document_id = ev.string_value(ev.only([
            document_id for document in documents for document_id in ev.nodes('cbc:ID', document)
        ]))
        return len(document_id) == 10 and ev.castable_as_date(document_id)

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-009]-If seller is icelandic and invoice contains supporting description EINDAGI invoice must "
                "have due date — Ef seljandi er íslenskur þá skal reikningur sem inniheldur eindaga (BT-122, "
                "DocumentDescription = EINDAGI) einnig hafa gjalddaga (BT-9).",
    )
    def IS_R_009(self, ev):
        return not self._documents(ev, ev.node, 'EINDAGI') or bool(ev.nodes('cbc:DueDate'))

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS'] | ubl-invoice:Invoice[$SupplierCountry = 'IS']",
        pattern=ICELAND,
        message="[IS-R-010]-If seller is icelandic and invoice contains supporting description EINDAGI the id date "
                "must be same or later than due date — Ef seljandi er íslenskur þá skal eindagi (BT-122, "
                "DocumentDescription = EINDAGI) skal vera sami eða síðar en gjalddagi (BT-9) ef eindagi er til "
                "staðar.",
    )
    def IS_R_010(self, ev):
        documents = self._documents(ev, ev.node, 'EINDAGI')
        if not documents:
            return True
        # (cbc:DueDate) <= (<the EINDAGI documents>/cbc:ID): a comparison of strings.
        document_ids = [
            ev.string_value(document_id) for document in documents for document_id in ev.nodes('cbc:ID', document)
        ]
        return any(
            ev.string_value(due_date) <= document_id
            for due_date in ev.nodes('cbc:DueDate')
            for document_id in document_ids
        )

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS' and $CustomerCountry = 'IS']/cac:AccountingCustomerParty"
        " | ubl-invoice:Invoice[$SupplierCountry = 'IS' and $CustomerCountry = 'IS']/cac:AccountingCustomerParty",
        pattern=ICELAND,
        message="[IS-R-004]-If seller and buyer are icelandic then the invoice shall contain the buyers icelandic "
                "legal identifier — Ef seljandi og kaupandi eru íslenskir þá skal reikningurinn innihalda íslenska "
                "kennitölu kaupanda (BT-47).",
    )
    def IS_R_004(self, ev):
        return '0196' in ev.nodes('cac:Party/cac:PartyLegalEntity/cbc:CompanyID/@schemeID')

    @context(
        "ubl-creditnote:CreditNote[$SupplierCountry = 'IS' and $CustomerCountry = 'IS']/cac:AccountingCustomerParty"
        " | ubl-invoice:Invoice[$SupplierCountry = 'IS' and $CustomerCountry = 'IS']/cac:AccountingCustomerParty",
        pattern=ICELAND,
        message="[IS-R-005]-If seller and buyer are icelandic then the invoice shall contain the buyers address with "
                "street name and zip code — Ef seljandi og kaupandi eru íslenskir þá skal heimilisfang kaupanda "
                "innihalda götuheiti og póstnúmer (BT-50 og BT-53)",
    )
    def IS_R_005(self, ev):
        return (
            bool(ev.nodes('cac:Party/cac:PostalAddress/cbc:StreetName'))
            and bool(ev.nodes('cac:Party/cac:PostalAddress/cbc:PostalZone'))
        )

    # -------------------------------------------------------------------------
    # Netherlands
    # -------------------------------------------------------------------------

    @context(
        'cbc:CreditNoteTypeCode[$supplierCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-001]-For suppliers in the Netherlands, if the document is a creditnote, the document MUST "
                "contain an invoice reference (cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID)",
    )
    def NL_R_001(self, ev):
        return bool(ev.nodes('cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID', ev.root))

    def _is_complete_dutch_address(self, ev, address):
        """ cbc:StreetName and cbc:CityName and cbc:PostalZone """
        return all(
            bool(ev.nodes(path, address)) for path in ('cbc:StreetName', 'cbc:CityName', 'cbc:PostalZone')
        )

    def _is_dutch_legal_id(self, ev, company_id):
        """ (contains(concat(' ', string-join(@schemeID, ' '), ' '), ' 0106 ')
        or contains(concat(' ', string-join(@schemeID, ' '), ' '), ' 0190 ')) and (normalize-bool(space(.)))
        """
        scheme_id = f" {' '.join(ev.nodes('@schemeID', company_id))} "
        return (' 0106 ' in scheme_id or ' 0190 ' in scheme_id) and bool(ev.normalize_space(company_id))

    @context(
        'cac:AccountingSupplierParty/cac:Party/cac:PostalAddress[$supplierCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-002]-For suppliers in the Netherlands the supplier's address "
                "(cac:AccountingSupplierParty/cac:Party/cac:PostalAddress) MUST contain street name "
                "(cbc:StreetName), city (cbc:CityName) and post code (cbc:PostalZone)",
    )
    def NL_R_002(self, ev):
        return self._is_complete_dutch_address(ev, ev.node)

    @context(
        'cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID[$supplierCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-003]-For suppliers in the Netherlands, the legal entity identifier MUST be either a KVK or "
                "OIN number (schemeID 0106 or 0190)",
    )
    def NL_R_003(self, ev):
        return self._is_dutch_legal_id(ev, ev.node)

    @context(
        'cac:AccountingCustomerParty/cac:Party/cac:PostalAddress[$supplierCountryIsNL and $customerCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-004]-For suppliers in the Netherlands, if the customer is in the Netherlands, the customer "
                "address (cac:AccountingCustomerParty/cac:Party/cac:PostalAddress) MUST contain the street name "
                "(cbc:StreetName), the city (cbc:CityName) and post code (cbc:PostalZone)",
    )
    def NL_R_004(self, ev):
        return self._is_complete_dutch_address(ev, ev.node)

    @context(
        'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID[$supplierCountryIsNL'
        ' and $customerCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-005]-For suppliers in the Netherlands, if the customer is in the Netherlands, the customer's "
                "legal entity identifier MUST be either a KVK or OIN number (schemeID 0106 or 0190)",
    )
    def NL_R_005(self, ev):
        return self._is_dutch_legal_id(ev, ev.node)

    @context(
        'cac:TaxRepresentativeParty/cac:PostalAddress[$supplierCountryIsNL and $taxRepresentativeCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-006]-For suppliers in the Netherlands, if the fiscal representative is in the Netherlands, "
                "the representative's address (cac:TaxRepresentativeParty/cac:PostalAddress) MUST contain street "
                "name (cbc:StreetName), city (cbc:CityName) and post code (cbc:PostalZone)",
    )
    def NL_R_006(self, ev):
        return self._is_complete_dutch_address(ev, ev.node)

    @context(
        'cac:LegalMonetaryTotal[$supplierCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-007]-For suppliers in the Netherlands, the supplier MUST provide a means of payment "
                "(cac:PaymentMeans) if the payment is from customer to supplier",
    )
    def NL_R_007(self, ev):
        # No payment means are needed when the payment is from the supplier to the customer.
        payable_amounts = ev.nodes('cbc:PayableAmount')
        if payable_amounts and ev.nodes('/ubl-invoice:Invoice') and ev.to_decimal(ev.only(payable_amounts)) <= 0:
            return True
        if payable_amounts and ev.nodes('/ubl-creditnote:CreditNote') and ev.to_decimal(ev.only(payable_amounts)) >= 0:
            return True
        return bool(ev.nodes('//cac:PaymentMeans'))

    @context(
        'cac:PaymentMeans[$supplierCountryIsNL and $customerCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-008]-For suppliers in the Netherlands, if the customer is in the Netherlands, the payment "
                "means code (cac:PaymentMeans/cbc:PaymentMeansCode) MUST be one of 30, 48, 49, 57, 58 or 59",
    )
    def NL_R_008(self, ev):
        code = ev.normalize_space(ev.only(ev.nodes('cbc:PaymentMeansCode')))
        return code in ('30', '48', '49', '57', '58', '59')

    @context(
        'cac:OrderLineReference/cbc:LineID[$supplierCountryIsNL]',
        pattern=NETHERLANDS,
        message="[NL-R-009]-For suppliers in the Netherlands, if an order line reference "
                "(cac:OrderLineReference/cbc:LineID) is used, there must be an order reference on the document level "
                "(cac:OrderReference/cbc:ID)",
    )
    def NL_R_009(self, ev):
        return bool(ev.nodes('cac:OrderReference/cbc:ID', ev.root))

    # -------------------------------------------------------------------------
    # Germany
    # -------------------------------------------------------------------------

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-001]-If both supplier and customer are located in Germany, an invoice shall contain '
                'information on "PAYMENT INSTRUCTIONS" (BG-16).',
    )
    def DE_R_001(self, ev):
        return bool(ev.nodes('cac:PaymentMeans'))

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-015]-If both supplier and customer are located in Germany, the element "Buyer reference" '
                '(BT-10) shall be provided.',
    )
    def DE_R_015(self, ev):
        return self._has_content(ev, ev.node, 'cbc:BuyerReference')

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-016]-If both supplier and customer are located in Germany, and if one of the VAT codes S, Z, '
                'E, AE, K, G, L, or M is used, an invoice shall contain at least one of the following elements: '
                '"Seller VAT identifier" (BT-31) or "Seller tax registration identifier" (BT-32) or "SELLER TAX '
                'REPRESENTATIVE PARTY" (BG-11).',
    )
    def DE_R_016(self, ev):
        # The VAT category codes of the document level allowances (BT-95: $BT-95-UBL-Inv is included in
        # $BT-95-UBL-CN) and charges (BT-102), and of the lines (BT-151).
        uses_supported_vat_code = any(
            self._strings(ev, allowance_charge, 'cbc:ChargeIndicator') & {'false', 'true'}
            and self._strings(ev, allowance_charge, 'cac:TaxCategory/cbc:ID') & SUPPORTED_VAT_CODES
            for allowance_charge in ev.nodes('cac:AllowanceCharge')
        ) or any(
            ev.string_value(category_id) in SUPPORTED_VAT_CODES
            for line_path in ('cac:InvoiceLine', 'cac:CreditNoteLine')
            for category_id in ev.nodes(f'{line_path}/cac:Item/cac:ClassifiedTaxCategory/cbc:ID')
        )
        return (
            not uses_supported_vat_code
            or bool(ev.nodes('cac:TaxRepresentativeParty'))
            # $BT-31orBT-32Path
            or self._has_content(ev, ev.node, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID')
        )

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-017]-If both supplier and customer are located in Germany, the element "Invoice type code" '
                '(BT-3) should only contain the following values from code list UNTDID 1001: 326 (Partial invoice), '
                '380 (Commercial invoice), 384 (Corrected invoice), 389 (Self-billed invoice), 381 (Credit note), '
                '875 (Partial construction invoice), 876 (Partial final construction invoice), 877 (Final '
                'construction invoice).',
    )
    def DE_R_017(self, ev):
        return (
            ev.normalize_space(ev.only(ev.nodes('cbc:InvoiceTypeCode'))) in SUPPORTED_INVOICE_TYPE_CODES
            or ev.normalize_space(ev.only(ev.nodes('cbc:CreditNoteTypeCode'))) in SUPPORTED_INVOICE_TYPE_CODES
        )

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-018]-If both supplier and customer are located in Germany, information on cash discounts for '
                'prompt payment (Skonto) shall be provided within the element "Payment terms" BT-20 in the following '
                'way: First segment "SKONTO", second segment amount of days ("TAGE=N"), third segment percentage '
                '("PROZENT=N"). Percentage must be separated by dot with two decimal places. In case the base value '
                'of the invoiced amount is not provided in BT-115 but as a partial amount, the base value shall be '
                'provided as fourth segment "BASISBETRAG=N" as semantic data type amount. Each entry shall start '
                'with a #, the segments must be separated by # and a row shall end with a #. A complete statement on '
                'cash discount for prompt payment shall end with a XML-conformant line break. All statements on cash '
                'discount for prompt payment shall be given in capital letters. Additional whitespaces (blanks, '
                'tabulators or line breaks) are not allowed. Other characters or texts than defined above are not '
                'allowed.',
    )
    def DE_R_018(self, ev):
        # every $line in cac:PaymentTerms/cbc:Note[1]/tokenize(., '(\r?\n)')[starts-with(normalize-space(.), '#')]
        # satisfies matches(normalize-space($line), $XR-SKONTO-REGEX)
        #   and matches(cac:PaymentTerms/cbc:Note[1]/tokenize(., '#.+#')[last()], '^\s*\n')
        notes = [
            ev.string_value(payment_terms_notes[0])
            for payment_terms in ev.nodes('cac:PaymentTerms')
            if (payment_terms_notes := ev.nodes('cbc:Note', payment_terms))
        ]
        lines = [
            line for note in notes if note for line in re.split(r'\r?\n', note) if ev.normalize_space(line).startswith('#')
        ]
        if not lines:
            return True
        if not all(SKONTO_RE.search(ev.normalize_space(line)) for line in lines):
            return False
        # The text after the last cash discount statement starts with a line break.
        last_token = ev.only([re.split(r'#[^\n\r]+#', note)[-1] for note in notes if note])
        return bool(re.match(r'[ \t\n\r]*\n', last_token or ''))

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-022]-If both supplier and customer are located in Germany, attached documents provided with '
                'an invoice in "ADDITIONAL SUPPORTING DOCUMENTS" (BG-24) shall have a unique filename (non '
                'case-sensitive) within the element ″Attached document″ (BT-125).',
    )
    def DE_R_022(self, ev):
        # The filename of each attachment is not the one of a preceding attachment.
        previous_filenames = set()
        for document in ev.nodes('cac:AdditionalDocumentReference'):
            filenames = set(ev.nodes('cac:Attachment/cbc:EmbeddedDocumentBinaryObject/@filename', document))
            if filenames & previous_filenames:
                return False
            previous_filenames |= filenames
        return True

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-026]-If both supplier and customer are located in Germany, and if "Invoice type code" (BT-3) '
                'contains the code 384 (Corrected invoice), "PRECEDING INVOICE REFERENCE" (BG-3) should be provided '
                'at least once.',
    )
    def DE_R_026(self, ev):
        return (
            not (
                ev.normalize_space(ev.only(ev.nodes('cbc:InvoiceTypeCode'))) == '384'
                or ev.normalize_space(ev.only(ev.nodes('cbc:CreditNoteTypeCode'))) == '384'
            )
            or bool(ev.nodes('cac:BillingReference/cac:InvoiceDocumentReference'))
        )

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-030]-If both supplier and customer are located in Germany, and if the group "DIRECT DEBIT" '
                '(BG-19) is delivered, the element "Bank assigned creditor identifier" (BT-90) shall be provided.',
    )
    def DE_R_030(self, ev):
        return (
            not ev.nodes('cac:PaymentMeans/cac:PaymentMandate')
            or 'SEPA' in ev.nodes('cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID/@schemeID')
            or 'SEPA' in ev.nodes('cac:PayeeParty/cac:PartyIdentification/cbc:ID/@schemeID')
        )

    @context(
        '(/ubl-invoice:Invoice | /ubl-creditnote:CreditNote)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-031]-If both supplier and customer are located in Germany, and if the group "DIRECT DEBIT" '
                '(BG-19) is delivered, the element "Debited account identifier" (BT-91) shall be provided.',
    )
    def DE_R_031(self, ev):
        return (
            not ev.nodes('cac:PaymentMeans/cac:PaymentMandate')
            or bool(ev.nodes('cac:PaymentMeans/cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID'))
        )

    @context(
        '(/ubl-invoice:Invoice/cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference'
        ' | /ubl-creditnote:CreditNote/cac:AdditionalDocumentReference/cac:Attachment/cac:ExternalReference)'
        '[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-T02]-If both supplier and customer are located in Germany, BT-124 "External document '
                'location" must contain an absolute URL with valid scheme.',
    )
    def DE_R_T02(self, ev):
        return bool(URL_RE.match(ev.string_value(ev.only(ev.nodes('cbc:URI')))))

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-002]-If both supplier and customer are located in Germany, the group "SELLER CONTACT" (BG-6) '
                'shall be provided.',
    )
    def DE_R_002(self, ev):
        return bool(ev.nodes('cac:Party/cac:Contact'))

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress)'
        '[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-003]-If both supplier and customer are located in Germany, the element "Seller city" (BT-37) '
                'shall be provided.',
    )
    def DE_R_003(self, ev):
        return self._has_content(ev, ev.node, 'cbc:CityName')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:PostalAddress)'
        '[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-004]-If both supplier and customer are located in Germany, the element "Seller post code" '
                '(BT-38) shall be provided.',
    )
    def DE_R_004(self, ev):
        return self._has_content(ev, ev.node, 'cbc:PostalZone')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:Contact'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:Contact)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-005]-If both supplier and customer are located in Germany, the element "Seller contact point" '
                '(BT-41) shall be provided.',
    )
    def DE_R_005(self, ev):
        return self._has_content(ev, ev.node, 'cbc:Name')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:Contact'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:Contact)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-006]-If both supplier and customer are located in Germany, the element "Seller contact '
                'telephone number" (BT-42) shall be provided.',
    )
    def DE_R_006(self, ev):
        return self._has_content(ev, ev.node, 'cbc:Telephone')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:Contact'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:Contact)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-007]-If both supplier and customer are located in Germany, the element "Seller contact email '
                'address" (BT-43) shall be provided.',
    )
    def DE_R_007(self, ev):
        return self._has_content(ev, ev.node, 'cbc:ElectronicMail')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:Contact'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:Contact)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-027]-If both supplier and customer are located in Germany, "Seller contact telephone number" '
                '(BT-42) should contain a valid telephone number. A valid telephone should consist of 3 digits '
                'minimum.',
    )
    def DE_R_027(self, ev):
        # matches(normalize-space(cbc:Telephone), '.*([0-9].*){3,}.*'): at least 3 digits.
        return sum(char in '0123456789' for char in ev.normalize_space(ev.only(ev.nodes('cbc:Telephone')))) >= 3

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingSupplierParty/cac:Party/cac:Contact'
        ' | /ubl-creditnote:CreditNote/cac:AccountingSupplierParty/cac:Party/cac:Contact)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-028]-If both supplier and customer are located in Germany, "Seller contact email address" '
                '(BT-43) should contain exactly one @-sign, which should not be framed by a whitespace or a dot but '
                'by at least two characters on each side. A dot should not be the first or last character.',
    )
    def DE_R_028(self, ev):
        return bool(EMAIL_RE.fullmatch(ev.normalize_space(ev.only(ev.nodes('cbc:ElectronicMail')))))

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingCustomerParty/cac:Party/cac:PostalAddress'
        ' | /ubl-creditnote:CreditNote/cac:AccountingCustomerParty/cac:Party/cac:PostalAddress)'
        '[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-008]-If both supplier and customer are located in Germany, the element "Buyer city" (BT-52) '
                'shall be provided.',
    )
    def DE_R_008(self, ev):
        return self._has_content(ev, ev.node, 'cbc:CityName')

    @context(
        '(/ubl-invoice:Invoice/cac:AccountingCustomerParty/cac:Party/cac:PostalAddress'
        ' | /ubl-creditnote:CreditNote/cac:AccountingCustomerParty/cac:Party/cac:PostalAddress)'
        '[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-009]-If both supplier and customer are located in Germany, the element "Buyer post code" '
                '(BT-53) shall be provided.',
    )
    def DE_R_009(self, ev):
        return self._has_content(ev, ev.node, 'cbc:PostalZone')

    @context(
        '(/ubl-invoice:Invoice/cac:Delivery/cac:DeliveryLocation/cac:Address'
        ' | /ubl-creditnote:CreditNote/cac:Delivery/cac:DeliveryLocation/cac:Address)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-010]-If both supplier and customer are located in Germany, the element "Deliver to city" '
                '(BT-77) shall be provided if the group "DELIVER TO ADDRESS" (BG-15) is delivered.',
    )
    def DE_R_010(self, ev):
        return self._has_content(ev, ev.node, 'cbc:CityName')

    @context(
        '(/ubl-invoice:Invoice/cac:Delivery/cac:DeliveryLocation/cac:Address'
        ' | /ubl-creditnote:CreditNote/cac:Delivery/cac:DeliveryLocation/cac:Address)[$supplierCountryIsDE'
        ' and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-011]-If both supplier and customer are located in Germany, the element "Deliver to post code" '
                '(BT-78) shall be provided if the group "DELIVER TO ADDRESS" (BG-15) is delivered.',
    )
    def DE_R_011(self, ev):
        return self._has_content(ev, ev.node, 'cbc:PostalZone')

    def _is_valid_german_iban(self, ev, payment_means, code, account_path):
        """ not(normalize-space(cbc:PaymentMeansCode) = <code>) or <the account is a valid IBAN> """
        return (
            ev.normalize_space(ev.only(ev.nodes('cbc:PaymentMeansCode', payment_means))) != code
            or _is_valid_iban(ev.string_value(ev.only(ev.nodes(account_path, payment_means))))
        )

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30' or normalize-space(cbc:PaymentMeansCode) = '58')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30'"
        " or normalize-space(cbc:PaymentMeansCode) = '58')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-019]-If both supplier and customer are located in Germany, the element "Payment account '
                'identifier" (BT-84) should contain a valid IBAN if code 58 SEPA is provided in "Payment means type '
                'code" (BT-81).',
    )
    def DE_R_019(self, ev):
        return self._is_valid_german_iban(ev, ev.node, '58', 'cac:PayeeFinancialAccount/cbc:ID')

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30' or normalize-space(cbc:PaymentMeansCode) = '58')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30'"
        " or normalize-space(cbc:PaymentMeansCode) = '58')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-023-1]-If both supplier and customer are German, if "Payment means type code" (BT-81) '
                'contains a code for credit transfer (30, 58), "CREDIT TRANSFER" (BG-17) shall be provided.',
    )
    def DE_R_023_1(self, ev):
        return bool(ev.nodes('cac:PayeeFinancialAccount'))

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30' or normalize-space(cbc:PaymentMeansCode) = '58')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '30'"
        " or normalize-space(cbc:PaymentMeansCode) = '58')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-023-2]-If both supplier and customer are located in Germany, and if "Payment means type code" '
                '(BT-81) contains a code for credit transfer (30, 58), BG-18 and BG-19 shall not be provided.',
    )
    def DE_R_023_2(self, ev):
        return not ev.nodes('cac:CardAccount') and not ev.nodes('cac:PaymentMandate')

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '48' or normalize-space(cbc:PaymentMeansCode) = '54'"
        " or normalize-space(cbc:PaymentMeansCode) = '55')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '48' or normalize-space(cbc:PaymentMeansCode) = '54'"
        " or normalize-space(cbc:PaymentMeansCode) = '55')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-024-1]-If both supplier and customer are located in Germany, and if "Payment means type code" '
                '(BT-81) contains a code for payment card (48, 54, 55), "PAYMENT CARD INFORMATION" (BG-18) shall be '
                'provided.',
    )
    def DE_R_024_1(self, ev):
        return bool(ev.nodes('cac:CardAccount'))

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '48' or normalize-space(cbc:PaymentMeansCode) = '54'"
        " or normalize-space(cbc:PaymentMeansCode) = '55')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '48' or normalize-space(cbc:PaymentMeansCode) = '54'"
        " or normalize-space(cbc:PaymentMeansCode) = '55')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-024-2]-If both supplier and customer are located in Germany, and if "Payment means type code" '
                '(BT-81) contains a code for payment card (48, 54, 55), BG-17 and BG-19 shall not be provided.',
    )
    def DE_R_024_2(self, ev):
        return not ev.nodes('cac:PayeeFinancialAccount') and not ev.nodes('cac:PaymentMandate')

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY, flag=WARNING,
        message='[DE-R-020]-If both supplier and customer are located in Germany, the element "Debited account '
                'identifier" (BT-91) should contain a valid IBAN if code 59 SEPA is provided in "Payment means type '
                'code" (BT-81).',
    )
    def DE_R_020(self, ev):
        return self._is_valid_german_iban(ev, ev.node, '59', 'cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID')

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-025-1]-If both supplier and customer are located in Germany, and if "Payment means type code" '
                '(BT-81) contains a code for direct debit (59), "DIRECT DEBIT" (BG-19) shall be provided.',
    )
    def DE_R_025_1(self, ev):
        return bool(ev.nodes('cac:PaymentMandate'))

    @context(
        '(/ubl-invoice:Invoice/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')]"
        ' | /ubl-creditnote:CreditNote/cac:PaymentMeans[count(cbc:PaymentMeansCode) <= 1'
        " and (normalize-space(cbc:PaymentMeansCode) = '59')])[$supplierCountryIsDE and $customerCountryIsDE]",
        pattern=GERMANY,
        message='[DE-R-025-2]-If both supplier and customer are located in Germany, and if "Payment means type code" '
                '(BT-81) contains a code for direct debit (59), BG-17 and BG-18 shall not be provided.',
    )
    def DE_R_025_2(self, ev):
        return not ev.nodes('cac:PayeeFinancialAccount') and not ev.nodes('cac:CardAccount')

    @context(
        '(/ubl-invoice:Invoice/cac:TaxTotal/cac:TaxSubtotal'
        ' | /ubl-creditnote:CreditNote/cac:TaxTotal/cac:TaxSubtotal)[$supplierCountryIsDE and $customerCountryIsDE]',
        pattern=GERMANY,
        message='[DE-R-014]-If both supplier and customer are located in Germany, the element "VAT category rate" '
                '(BT-119) shall be provided.',
    )
    def DE_R_014(self, ev):
        return self._has_content(ev, ev.node, 'cac:TaxCategory/cbc:Percent')

    # -----------------------------------------------------------------------------------------------------------------
    # Pattern 'Restricted code lists and formatting'.
    # -----------------------------------------------------------------------------------------------------------------

    def _tax_category_id(self, ev, tax_category):
        """ normalize-space(cbc:ID) """
        return ev.normalize_space(ev.only(ev.nodes('cbc:ID', tax_category)))

    @context(
        'cbc:EmbeddedDocumentBinaryObject[@mimeCode]',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL001]-Mime code must be according to subset of IANA code list.",
    )
    def PEPPOL_EN16931_CL001(self, ev):
        return ev.attr('mimeCode') in MIMECODE

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator = 'false']/cbc:AllowanceChargeReasonCode",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL002]-Reason code MUST be according to subset of UNCL 5189 D.16B.",
    )
    def PEPPOL_EN16931_CL002(self, ev):
        return ev.normalize_space(ev.only(ev.nodes('text()'))) in UNCL5189

    @context(
        "cac:AllowanceCharge[cbc:ChargeIndicator = 'true']/cbc:AllowanceChargeReasonCode",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL003]-Reason code MUST be according to UNCL 7161 D.16B.",
    )
    def PEPPOL_EN16931_CL003(self, ev):
        return ev.normalize_space(ev.only(ev.nodes('text()'))) in UNCL7161

    @context(
        'cac:InvoicePeriod/cbc:DescriptionCode',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL006]-Invoice period description code must be according to UNCL 2005 D.16B.",
    )
    def PEPPOL_EN16931_CL006(self, ev):
        return ev.normalize_space(ev.only(ev.nodes('text()'))) in UNCL2005

    @context(
        'cbc:Amount | cbc:BaseAmount | cbc:PriceAmount | cbc:TaxAmount | cbc:TaxableAmount'
        ' | cbc:LineExtensionAmount | cbc:TaxExclusiveAmount | cbc:TaxInclusiveAmount | cbc:AllowanceTotalAmount'
        ' | cbc:ChargeTotalAmount | cbc:PrepaidAmount | cbc:PayableRoundingAmount | cbc:PayableAmount',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL007]-Currency code must be according to ISO 4217:2005",
    )
    def PEPPOL_EN16931_CL007(self, ev):
        return ev.attr('currencyID') in ISO4217

    @context(
        'cbc:InvoiceTypeCode',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0100]-Invoice type code MUST be set according to the profile.",
    )
    def PEPPOL_EN16931_P0100(self, ev):
        return ev.variables['profile'] not in ('01', '02') or ev.normalize_space(ev.only(ev.nodes('text()'))) in PROFILE_INVOICE_TYPE_CODES

    @context(
        'cbc:InvoiceTypeCode',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0112]-Invoice type code 326 or 384 are only allowed when both buyer and seller are "
                "German organizations",
    )
    def PEPPOL_EN16931_P0112(self, ev):
        return ev.normalize_space(ev.node) not in ('326', '384') or ev.variables.all('supplierCountryIsDE', 'customerCountryIsDE')

    @context(
        'cbc:CreditNoteTypeCode',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0101]-Credit note type code MUST be set according to the profile.",
    )
    def PEPPOL_EN16931_P0101(self, ev):
        return ev.variables['profile'] not in ('01', '02') or ev.normalize_space(ev.only(ev.nodes('text()'))) in PROFILE_CREDIT_NOTE_TYPE_CODES

    @context(
        'cbc:IssueDate | cbc:DueDate | cbc:TaxPointDate | cbc:StartDate | cbc:EndDate | cbc:ActualDeliveryDate',
        pattern=RESTRICTED_CODE_LISTS, message="[PEPPOL-EN16931-F001]-A date MUST be formatted YYYY-MM-DD.",
    )
    def PEPPOL_EN16931_F001(self, ev):
        # string-length(text()) = 10 and (string(.) castable as xs:date)
        return len(ev.string_value(ev.only(ev.nodes('text()')))) == 10 and ev.castable_as_date(ev.string_value(ev.node))

    @context(
        'cbc:EndpointID[@schemeID]',
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-CL008]-Electronic address identifier scheme must be from the codelist \"Electronic "
                "Address Identifier Scheme\"",
    )
    def PEPPOL_EN16931_CL008(self, ev):
        return ev.attr('schemeID') in EAID

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-G']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0104]-Tax Category G MUST be used when exemption reason code is VATEX-EU-G",
    )
    def PEPPOL_EN16931_P0104(self, ev):
        return self._tax_category_id(ev, ev.node) == 'G'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-O']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0105]-Tax Category O MUST be used when exemption reason code is VATEX-EU-O",
    )
    def PEPPOL_EN16931_P0105(self, ev):
        return self._tax_category_id(ev, ev.node) == 'O'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-IC']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0106]-Tax Category K MUST be used when exemption reason code is VATEX-EU-IC",
    )
    def PEPPOL_EN16931_P0106(self, ev):
        return self._tax_category_id(ev, ev.node) == 'K'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-AE']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0107]-Tax Category AE MUST be used when exemption reason code is VATEX-EU-AE",
    )
    def PEPPOL_EN16931_P0107(self, ev):
        return self._tax_category_id(ev, ev.node) == 'AE'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-D']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0108]-Tax Category E MUST be used when exemption reason code is VATEX-EU-D",
    )
    def PEPPOL_EN16931_P0108(self, ev):
        return self._tax_category_id(ev, ev.node) == 'E'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-F']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0109]-Tax Category E MUST be used when exemption reason code is VATEX-EU-F",
    )
    def PEPPOL_EN16931_P0109(self, ev):
        return self._tax_category_id(ev, ev.node) == 'E'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-I']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0110]-Tax Category E MUST be used when exemption reason code is VATEX-EU-I",
    )
    def PEPPOL_EN16931_P0110(self, ev):
        return self._tax_category_id(ev, ev.node) == 'E'

    @context(
        'cac:TaxCategory[count(cbc:TaxExemptionReasonCode) = 1'
        " and translate(cbc:TaxExemptionReasonCode, 'abcdefghijklmnopqrstuvwxyzıſ', 'ABCDEFGHIJKLMNOPQRSTUVWXYZIS') = "
        "'VATEX-EU-J']",
        pattern=RESTRICTED_CODE_LISTS,
        message="[PEPPOL-EN16931-P0111]-Tax Category E MUST be used when exemption reason code is VATEX-EU-J",
    )
    def PEPPOL_EN16931_P0111(self, ev):
        return self._tax_category_id(ev, ev.node) == 'E'
