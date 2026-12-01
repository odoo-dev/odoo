from odoo import _, models
from odoo.tools import html2plaintext
from odoo.tools.business_data import street_split

from odoo.addons.account_edi_ubl_cii.models.account_edi_common import FloatFmt

DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID = '320'

UBL_TO_OIOUBL_TAX_CATEGORY_ID_MAPPING = {
    # Simple mapping between tax type provided in UBL and what is accepted in OIOUBL
    # https://docs.peppol.eu/poacc/billing/3.0/codelist/UNCL5305/
    # https://www.oioubl.info/codelists/en/urn_oioubl_id_taxcategoryid-1.1.html
    'AE': 'ReverseCharge',
    'E': 'ZeroRated',
    'S': 'StandardRated',
    'Z': 'ZeroRated',
    'G': 'ZeroRated',
    'O': 'ZeroRated',
    'K': 'ReverseCharge',
    'L': 'ZeroRated',
    'M': 'ZeroRated',
}

SCHEME_ID_MAPPING = {
    '0088': 'GLN',
    '0184': 'DK:CVR',
    '9918': 'IBAN',
    '0198': 'DK:SE',
}

# The VAT tax scheme of OIOUBL https://www.oioubl.info/Classes/en/TaxScheme.html
OIOUBL_TAX_SCHEME_NODE = {
    'cbc:ID': {
        '_text': 63,
        'schemeID': 'urn:oioubl:id:taxschemeid-1.5',
    },
    'cbc:Name': {'_text': 'Moms'},
}


def format_vat_number(partner, vat):
    vat = (vat or '').replace(' ', '')
    if vat[:2].isnumeric():
        vat = partner.country_code.upper() + vat
    return vat


class AccountEdiXmlOIOUBL21(models.AbstractModel):
    """ OIOUBL 2.1, the Danish UBL 2.1 customization used on NemHandel.

    OIOUBL is not a CIUS of EN 16931: it has its own code lists (tax categories, tax scheme, address format) and
    rules, so the format is built on the generic account.edi.ubl helpers.

    * Documentation: https://www.oioubl.info
    * Schematron: https://rep.erst.dk/git/openebusiness/common/-/tree/master/resources/Schematrons/OIOUBL
    """
    _name = "account.edi.xml.oioubl_21"
    _inherit = 'account.edi.ubl'
    _description = "OIOUBL 2.1"

    # -------------------------------------------------------------------------
    # EXPORT
    # -------------------------------------------------------------------------

    def _export_invoice_filename(self, invoice):
        return f"{invoice.name.replace('/', '_')}_oioubl_21.xml"

    def _get_customization_id(self, process_type='billing'):
        if process_type == 'billing':
            return 'OIOUBL-2.1'

    def _export_document(self, vals):
        # EXTENDS account.edi.ubl
        vals = super()._export_document(vals)
        # OIOUBL needs the amounts formatted with 2 decimals, whatever the currency precision.
        self._oioubl_format_amounts(vals['document_node'])
        return vals

    def _oioubl_format_amounts(self, node):
        if isinstance(node, list):
            for sub_node in node:
                self._oioubl_format_amounts(sub_node)
        elif isinstance(node, dict):
            # The unit prices keep their own precision (see '_ubl_add_line_price_node').
            if 'currencyID' in node and isinstance(node.get('_text'), FloatFmt) and not node.get('_oioubl_keep_dp'):
                node['_text'] = FloatFmt(node['_text'], min_dp=2)
            for key, sub_node in node.items():
                if not key.startswith('_'):
                    self._oioubl_format_amounts(sub_node)

    def _export_document_node_constraints(self, vals):
        # EXTENDS account.edi.ubl
        constraints = super()._export_document_node_constraints(vals)
        if not self._is_document(vals, 'invoice', 'credit_note', 'self_invoice', 'self_credit_note'):
            return constraints

        invoice = vals['invoice']
        constraints.update(self._invoice_constraints_common(invoice))
        constraints.update({
            'oioubl21_supplier_name_required': self._check_required_fields(vals['supplier'], 'name'),
            'oioubl21_customer_name_required': self._check_required_fields(vals['customer'].commercial_partner_id, 'name'),
            'oioubl21_invoice_name_required': self._check_required_fields(invoice, 'name'),
            'oioubl21_invoice_date_required': self._check_required_fields(invoice, 'invoice_date'),
        })

        for partner_type in ('supplier', 'customer'):
            partner = vals[partner_type]
            building_number = street_split(partner.street).get('street_number')
            if not building_number:
                constraints[f"oioubl21_{partner_type}_building_number_required"] = _("The following partner's street number is missing: %s", partner.display_name)
            if partner.country_code == "FR" and not partner.commercial_partner_id._get_additional_identifier('FR_SIRET'):
                constraints["oioubl21_siret_required_for_french_partner"] = _("A SIRET is required for the french partner: %s", partner.display_name)
            constraints[f'oioubl21_{partner_type}_vat_required'] = self._check_required_fields(partner.commercial_partner_id, 'vat')
            if not vals['supplier']._get_additional_identifier('DK_CVR'):
                constraints['oioubl21_supplier_cvr_required'] = _("The Danish CVR is required for the supplier: %s", vals['supplier'].display_name)

        return constraints

    def _get_document_type_code_node(self, invoice, invoice_data):
        # EXTENDS account.edi.ubl
        # http://www.datypic.com/sc/ubl20/e-cbc_DocumentTypeCode.html
        return {
            '_text': '380' if invoice.move_type == 'out_invoice' else '381',
            'listAgencyID': '6',
            'listID': 'UN/ECE 1001',
        }

    # -------------------------------------------------------------------------
    # EXPORT: Header nodes
    # -------------------------------------------------------------------------

    def _ubl_add_version_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_version_id_node(vals)
        vals['document_node']['cbc:UBLVersionID']['_text'] = '2.1'

    def _ubl_add_customization_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_customization_id_node(vals)
        vals['document_node']['cbc:CustomizationID']['_text'] = self._get_customization_id()

    def _ubl_add_profile_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_profile_id_node(vals)
        vals['document_node']['cbc:ProfileID'] = {
            '_text': 'Procurement-BilSim-1.0',
            'schemeID': 'urn:oioubl:id:profileid-1.6',
            'schemeAgencyID': DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID,
        }

    def _ubl_add_due_date_node(self, vals):
        # EXTENDS account.edi.ubl
        # There is no due date on a credit note in UBL 2.1.
        super()._ubl_add_due_date_node(vals)
        if not self._is_document(vals, 'invoice'):
            vals['document_node']['cbc:DueDate']['_text'] = None

    def _ubl_add_invoice_type_code_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_invoice_type_code_node(vals)
        vals['document_node']['cbc:InvoiceTypeCode'].update({
            'listID': 'urn:oioubl:codelist:invoicetypecode-1.2',
            'listAgencyID': DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID,
        })

    def _ubl_add_credit_note_type_code_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_credit_note_type_code_node(vals)
        vals['document_node']['cbc:CreditNoteTypeCode'].update({
            'listID': 'urn:oioubl:codelist:invoicetypecode-1.2',
            'listAgencyID': DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID,
        })

    def _ubl_add_notes_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_notes_nodes(vals)
        if self._is_document(vals, 'invoice', 'credit_note', 'self_invoice', 'self_credit_note') and (narration := vals['invoice'].narration):
            vals['document_node']['cbc:Note'].append({'_text': html2plaintext(narration)})

    def _ubl_add_tax_currency_code_node(self, vals):
        # OVERRIDE account.edi.ubl
        # All the amounts, taxes included, are expressed in the document currency.
        self._ubl_add_tax_currency_code_node_empty(vals)

    def _ubl_add_buyer_reference_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_buyer_reference_node(vals)
        vals['document_node']['cbc:BuyerReference']['_text'] = vals['customer'].commercial_partner_id.ref or None

    # -------------------------------------------------------------------------
    # EXPORT: Party nodes
    # -------------------------------------------------------------------------

    def _ubl_get_partner_address_node(self, vals, partner):
        # EXTENDS account.edi.ubl
        # https://www.oioubl.info/Classes/en/Address.html
        node = super()._ubl_get_partner_address_node(vals, partner)
        address = street_split(partner.street)
        node.update({
            'cbc:AddressFormatCode': {
                # could be 'UN/CEFACT codelist 3477' instead of StructuredDK' for partner out of DK
                # not implemented yet because `StructuredDK` seems more than enough
                '_text': 'StructuredDK',
                'listAgencyID': DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID,
                'listID': 'urn:oioubl:codelist:addressformatcode-1.1',
            },
            'cbc:StreetName': {'_text': address.get('street_name')},
            'cbc:BuildingNumber': {'_text': address.get('street_number')},
        })
        return node

    def _ubl_add_party_endpoint_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_party_endpoint_id_node(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        if partner.nemhandel_identifier_type and partner.nemhandel_identifier_value:
            prefix = 'DK' if partner.nemhandel_identifier_type in {'0184', '0198'} else ''
            vals['party_node']['cbc:EndpointID'] = {
                '_text': f'{prefix}{partner.nemhandel_identifier_value}',
                'schemeID': SCHEME_ID_MAPPING[partner.nemhandel_identifier_type],
            }

    def _ubl_add_party_identification_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_party_identification_nodes(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        if partner.nemhandel_identifier_value or partner.ref:
            prefix = 'DK' if partner.nemhandel_identifier_type in {'0184', '0198'} else ''
            vals['party_node']['cac:PartyIdentification'].append({
                'cbc:ID': {
                    '_text': f'{prefix}{partner.nemhandel_identifier_value or partner.ref}',
                    'schemeID': SCHEME_ID_MAPPING.get(partner.nemhandel_identifier_type),
                },
            })

    def _ubl_add_party_tax_scheme_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        # Only DK:SE for PartyTaxScheme https://oioubl21.oioubl.dk/Classes/da/PartyTaxScheme.html
        nodes = vals['party_node']['cac:PartyTaxScheme'] = []
        partner = vals['party_vals']['partner'].commercial_partner_id
        vat = format_vat_number(partner, partner.vat)
        if partner.vat and vat != '/':
            nodes.append({
                'cbc:RegistrationName': {'_text': partner.name},
                'cbc:CompanyID': {
                    '_text': vat,
                    'schemeID': 'DK:SE' if vat[:2] == 'DK' else 'ZZZ',
                },
                'cac:RegistrationAddress': self._ubl_get_partner_address_node(vals, partner),
                'cac:TaxScheme': OIOUBL_TAX_SCHEME_NODE,
            })

    def _ubl_add_party_legal_entity_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        # Even if not enforced by Schematron, only CVR (CPR which we don't use) can be used
        # https://oioubl21.oioubl.dk/Classes/da/PartyLegalEntity.html
        partner = vals['party_vals']['partner'].commercial_partner_id
        vat = format_vat_number(partner, partner.vat)
        # Legal registration id, country-prefixed (DK CVR, FR SIRET, ...); fall back to the VAT.
        legal_value = partner._get_preferred_legal_entity_identifier_vals().get('value')
        cvr = format_vat_number(partner, legal_value) or vat
        vals['party_node']['cac:PartyLegalEntity'] = [{
            'cbc:RegistrationName': {'_text': partner.name},
            'cbc:CompanyID': {
                '_text': cvr,
                'schemeID': 'DK:CVR' if vat[:2] == 'DK' else 'ZZZ',
            },
            'cac:RegistrationAddress': self._ubl_get_partner_address_node(vals, partner),
        }]

    def _ubl_add_party_contact_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_party_contact_node(vals)
        vals['party_node']['cac:Contact']['cbc:ID']['_text'] = vals['party_vals']['partner'].id

    def _ubl_get_delivery_node_from_delivery_address(self, vals):
        # EXTENDS account.edi.ubl
        node = super()._ubl_get_delivery_node_from_delivery_address(vals)
        node['cac:DeliveryParty'] = None
        return node

    # -------------------------------------------------------------------------
    # EXPORT: Payment nodes
    # -------------------------------------------------------------------------

    def _ubl_add_payment_means_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        nodes = vals['document_node']['cac:PaymentMeans'] = []
        if not self._is_document(vals, 'invoice', 'credit_note', 'self_invoice', 'self_credit_note'):
            return

        invoice = vals['invoice']
        partner_bank = invoice.partner_bank_id
        payee_financial_account_node = None
        if partner_bank:
            payee_financial_account_node = self._ubl_get_payment_means_payee_financial_account_node_from_partner_bank(vals, partner_bank)
            branch_node = payee_financial_account_node.get('cac:FinancialInstitutionBranch')
            if partner_bank in vals['supplier'].bank_ids and branch_node and branch_node.get('cac:FinancialInstitution'):
                branch_node['cac:FinancialInstitution']['cac:Address'] = None

        nodes.append({
            # The payment means can't be deduced from the invoice and the code 30 is not allowed in Denmark: 1 (unknown).
            'cbc:PaymentMeansCode': {
                '_text': 1,
                'name': 'unknown',
            },
            'cbc:PaymentDueDate': {'_text': invoice.invoice_date_due or invoice.invoice_date},
            'cbc:InstructionID': {'_text': invoice.payment_reference},
            'cbc:PaymentID': {'_text': invoice.payment_reference or invoice.name},
            'cac:PayeeFinancialAccount': payee_financial_account_node,
        })

    def _ubl_add_payment_terms_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        # One PaymentTerms per installment, with its amount and settlement period.
        nodes = vals['document_node']['cac:PaymentTerms'] = []
        if not self._is_document(vals, 'invoice', 'credit_note', 'self_invoice', 'self_credit_note'):
            return

        invoice = vals['invoice']
        if not (payment_term := invoice.invoice_payment_term_id):
            return

        sign = 1 if invoice.is_inbound(include_receipts=True) else -1
        for line in invoice.line_ids.filtered(lambda line: line.display_type == 'payment_term').sorted('date_maturity'):
            nodes.append({
                'cbc:ID': {'_text': line.id},
                'cbc:Note': {'_text': html2plaintext(payment_term.note)},
                'cbc:Amount': {
                    '_text': FloatFmt(sign * line.amount_currency, min_dp=2),
                    'currencyID': line.currency_id.name,
                },
                'cac:SettlementPeriod': {
                    'cbc:StartDate': {'_text': invoice.invoice_date},
                    'cbc:EndDate': {'_text': line.date_maturity},
                },
            })

    # -------------------------------------------------------------------------
    # EXPORT: Tax nodes
    # -------------------------------------------------------------------------

    def _ubl_tax_totals_node_grouping_key(self, base_line, tax_data, vals, currency):
        # EXTENDS account.edi.ubl
        tax_total_keys = super()._ubl_tax_totals_node_grouping_key(base_line, tax_data, vals, currency)

        # A single TaxTotal, in the document currency.
        if currency != vals['currency']:
            return {'tax_category_key': None, 'tax_subtotal_key': None, 'tax_total_key': None}

        # No WithholdingTaxTotal in OIOUBL: the withholding taxes are part of the TaxTotal.
        for key in ('tax_total_key', 'tax_subtotal_key', 'tax_category_key'):
            if tax_total_keys[key]:
                tax_total_keys[key]['is_withholding'] = False
        return tax_total_keys

    def _ubl_get_tax_subtotal_node(self, vals, tax_subtotal):
        # EXTENDS account.edi.ubl
        # No 'percent' node in OIOUBL https://www.oioubl.info/Classes/en/TaxSubtotal.html
        node = super()._ubl_get_tax_subtotal_node(vals, tax_subtotal)
        node['cbc:Percent'] = None
        return node

    def _oioubl_convert_tax_category_node(self, node):
        # TaxCategory https://www.oioubl.info/Classes/en/TaxCategory.html
        node['cbc:ID'] = {
            '_text': UBL_TO_OIOUBL_TAX_CATEGORY_ID_MAPPING.get(node['cbc:ID']['_text']),
            'schemeID': 'urn:oioubl:id:taxcategoryid-1.3',
            'schemeAgencyID': DANISH_NATIONAL_IT_AND_TELECOM_AGENCY_ID,
        }
        node['cac:TaxScheme'] = OIOUBL_TAX_SCHEME_NODE
        # OIOUBL can't contain name for category
        # [W-LIB230] Name should only be used within NES profiles
        node['cbc:Name'] = None
        return node

    def _ubl_get_tax_category_node(self, vals, tax_category):
        # EXTENDS account.edi.ubl
        return self._oioubl_convert_tax_category_node(super()._ubl_get_tax_category_node(vals, tax_category))

    def _ubl_get_line_item_node_classified_tax_category_node(self, vals, tax_category):
        # EXTENDS account.edi.ubl
        node = super()._ubl_get_line_item_node_classified_tax_category_node(vals, tax_category)
        node['cbc:TaxExemptionReasonCode']['_text'] = tax_category.get('tax_exemption_reason_code')
        node['cbc:TaxExemptionReason']['_text'] = tax_category.get('tax_exemption_reason')
        return self._oioubl_convert_tax_category_node(node)

    # -------------------------------------------------------------------------
    # EXPORT: Monetary total nodes
    # -------------------------------------------------------------------------

    def _ubl_add_legal_monetary_total_tax_exclusive_amount_node(self, vals, in_foreign_currency=True):
        # EXTENDS account.edi.ubl
        # In OIOUBL context, TaxExclusiveAmount means "tax only".
        super()._ubl_add_legal_monetary_total_tax_exclusive_amount_node(vals, in_foreign_currency=in_foreign_currency)
        node = vals['legal_monetary_total_node']
        tax_amount = sum(
            tax_total_node['cbc:TaxAmount']['_text']
            for tax_total_node in vals['document_node']['cac:TaxTotal']
        )
        node['cbc:TaxExclusiveAmount']['_text'] = FloatFmt(tax_amount, min_dp=2)

    def _ubl_add_legal_monetary_total_tax_inclusive_amount_node(self, vals, in_foreign_currency=True):
        # EXTENDS account.edi.ubl
        # The base computes it from TaxExclusiveAmount, which holds the tax amount in OIOUBL: restore it meanwhile.
        node = vals['legal_monetary_total_node']
        tax_amount_node = node['cbc:TaxExclusiveAmount']
        line_extension_amount = node['cbc:LineExtensionAmount']['_text']
        node['cbc:TaxExclusiveAmount'] = {**tax_amount_node, '_text': line_extension_amount}
        super()._ubl_add_legal_monetary_total_tax_inclusive_amount_node(vals, in_foreign_currency=in_foreign_currency)
        node['cbc:TaxExclusiveAmount'] = tax_amount_node

    def _ubl_add_legal_monetary_total_prepaid_payable_amount_node(self, vals, in_foreign_currency=True):
        # EXTENDS account.edi.ubl
        # PrepaidAmount must not be present if equal to 0
        super()._ubl_add_legal_monetary_total_prepaid_payable_amount_node(vals, in_foreign_currency=in_foreign_currency)
        node = vals['legal_monetary_total_node']
        if not node['cbc:PrepaidAmount']['_text']:
            node['cbc:PrepaidAmount'] = None

    # -------------------------------------------------------------------------
    # EXPORT: Line nodes
    # -------------------------------------------------------------------------

    def _ubl_add_line_allowance_charge_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_allowance_charge_nodes(vals)
        self._ubl_add_line_allowance_charge_nodes_for_discount(vals)

    def _ubl_get_line_allowance_charge_discount_node(self, vals, discount_values):
        # EXTENDS account.edi.ubl
        node = super()._ubl_get_line_allowance_charge_discount_node(vals, discount_values)
        node['cbc:MultiplierFactorNumeric'] = None
        node['cbc:AllowanceChargeReason'] = None
        node['cbc:BaseAmount'] = None
        node['cac:TaxCategory'] = [
            self._ubl_get_tax_category_node(vals, tax_category)
            for tax_category in self._oioubl_get_line_tax_categories(vals, discount_values['currency']).values()
        ]
        return node

    def _oioubl_get_line_tax_categories(self, vals, currency):
        """ The tax categories of the line, with their base and tax amounts in the given currency. """
        AccountTax = self.env['account.tax']
        base_line = vals['line_vals']['base_line']
        suffix = '_currency' if currency == base_line['currency_id'] else ''
        aggregated_values = AccountTax._aggregate_base_line_tax_details(
            base_line=base_line,
            grouping_function=lambda base_line, tax_data: self._ubl_tax_totals_node_grouping_key(
                base_line, tax_data, vals, currency,
            )['tax_category_key'],
        )
        return {
            grouping_key: {
                **grouping_key,
                'base_amount': values[f'base_amount{suffix}'],
                'tax_amount': values[f'tax_amount{suffix}'],
            }
            for grouping_key, values in aggregated_values.items()
            if grouping_key
        }

    def _ubl_add_line_tax_totals_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # OIOUBL requires the taxes of each line.
        super()._ubl_add_line_tax_totals_nodes(vals)
        currency = vals['line_vals']['base_line']['currency_id']
        tax_categories = self._oioubl_get_line_tax_categories(vals, currency)
        if not tax_categories:
            return

        vals['line_node']['cac:TaxTotal'].append({
            'cbc:TaxAmount': {
                '_text': FloatFmt(sum(values['tax_amount'] for values in tax_categories.values()), min_dp=2),
                'currencyID': currency.name,
            },
            'cac:TaxSubtotal': [
                {
                    'cbc:TaxableAmount': {
                        '_text': FloatFmt(values['base_amount'], min_dp=2),
                        'currencyID': currency.name,
                    },
                    'cbc:TaxAmount': {
                        '_text': FloatFmt(values['tax_amount'], min_dp=2),
                        'currencyID': currency.name,
                    },
                    'cac:TaxCategory': self._ubl_get_tax_category_node(vals, values),
                }
                for values in tax_categories.values()
            ],
        })

    def _ubl_add_line_price_node(self, vals, in_foreign_currency=True):
        # OVERRIDE account.edi.ubl
        # Rule F-INV348 enforces that LineExtensionAmount equals PriceAmount * Quantity: the price is net of the
        # line discount.
        base_line = vals['line_vals']['base_line']
        currency = base_line['currency_id'] if in_foreign_currency else vals['company_currency']
        product_price_dp = self.env['decimal.precision'].precision_get('Product Price')
        raw_gross_total_excluded = self.env['account.tax']._get_gross_total_without_tax(
            base_line=base_line,
            company=vals['company'],
            in_foreign_currency=in_foreign_currency,
        )
        gross_price_unit = self.env['account.tax']._get_price_unit_without_tax(
            base_line=base_line,
            company=vals['company'],
            raw_gross_total_excluded=raw_gross_total_excluded,
            in_foreign_currency=in_foreign_currency,
        )
        vals['line_node']['cac:Price'] = {
            'cbc:PriceAmount': {
                '_text': FloatFmt(gross_price_unit * (1 - base_line['discount'] / 100), min_dp=1, max_dp=product_price_dp),
                'currencyID': currency.name,
                '_oioubl_keep_dp': True,
            },
        }

    # -------------------------------------------------------------------------
    # IMPORT
    # -------------------------------------------------------------------------

    def _import_ubl_invoice_line_add_price_unit_quantity_discount(self, collected_values):
        # EXTENDS 'account.edi.ubl'
        # In OIOUBL, the PriceAmount is net of the line allowances/charges (see '_ubl_add_line_price_node').
        # Restore the gross price unit so that the line allowances are kept as a discount.
        super()._import_ubl_invoice_line_add_price_unit_quantity_discount(collected_values)
        to_write = collected_values['to_write']
        quantity = to_write['quantity']
        if not quantity or not collected_values['line_tree'].findtext('./{*}Price/{*}PriceAmount'):
            return

        total_allowances = sum(allowance['amount'] for allowance in collected_values['allowances'])
        total_charges = sum(charge['amount'] for charge in collected_values['charges'])
        discount_amount = to_write['price_unit'] * quantity * to_write['discount'] / 100
        to_write['price_unit'] += (total_allowances - total_charges) / quantity
        gross_subtotal = to_write['price_unit'] * quantity
        to_write['discount'] = (discount_amount * 100 / gross_subtotal) if gross_subtotal else 0.0

    def _import_ubl_invoice_get_tax_exclusive_amount(self, collected_values):
        # EXTENDS 'account.edi.ubl'
        # In OIOUBL, TaxExclusiveAmount holds the tax amount (see '_ubl_add_legal_monetary_total_tax_exclusive_amount_node').
        tree = collected_values['tree']
        tax_amount_str = tree.findtext('./{*}LegalMonetaryTotal/{*}TaxExclusiveAmount')
        tax_inclusive_amount_str = tree.findtext('./{*}LegalMonetaryTotal/{*}TaxInclusiveAmount')
        if not tax_amount_str or not tax_inclusive_amount_str:
            return None
        return float(tax_inclusive_amount_str) - float(tax_amount_str)
