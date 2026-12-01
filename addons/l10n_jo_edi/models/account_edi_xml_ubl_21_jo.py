import functools
import re
from types import SimpleNamespace

from odoo import models
from odoo.tools import float_compare, float_round, float_is_zero, html2plaintext
from odoo.addons.account_edi_ubl_cii.models.account_edi_common import FloatFmt

JO_MAX_DP = 9


class HashableNamespace(SimpleNamespace):
    """ We need to use a hashable namespace to be able to use it as a key in a dictionary.
    This is because the `SimpleNamespace` class is not hashable by default.
    """
    def __hash__(self):
        return hash(self.name)


class AccountEdiXmlUBL21JO(models.AbstractModel):
    """ JoFotara, the e-invoicing system of the Jordanian Income and Sales Tax Department (ISTD), in UBL 2.1.

    JoFotara is not based on EN 16931 and its web-service has no tolerance on the amounts: they are computed with a
    rounding per line at 9 decimals and reported with the 'JO' currency, the credit notes are reported as invoices
    and the line discounts are recapped in a single document level allowance. The format is thus built on the
    generic account.edi.ubl helpers.

    * Documentation: https://www.istd.gov.jo (JoFotara API technical guide)
    """
    _name = 'account.edi.xml.ubl_21.jo'
    _inherit = 'account.edi.ubl'
    _description = 'UBL 2.1 (JoFotara)'

    # -------------------------------------------------------------------------
    # EXPORT
    # -------------------------------------------------------------------------

    def _export_invoice_filename(self, invoice):
        return f"{invoice.name.replace('/', '_')}_ubl_21.xml"

    def _ubl_add_values_document_type(self, vals):
        # OVERRIDE account.edi.ubl
        # Only use Invoice in JO, even for credit and debit notes.
        self._define_document_type(vals, 'invoice')

    def _ubl_prepare_base_lines(self, vals):
        # OVERRIDE account.edi.ubl
        # The base lines are computed with the JoFotara precision instead (see '_init_invoice_export_values').
        vals['_ubl_values'] = {}

    def _init_invoice_export_values(self, invoice):
        # EXTENDS account.edi.ubl
        vals = super()._init_invoice_export_values(invoice)

        # We cannot use a new `res.currency` record to round to 9 decimals, because the
        # `res.currency.rounding` field definition prevents rounding to more than 6 decimal places.
        vals['currency_9_dp'] = HashableNamespace(
            name='JO',  # Every amount will be reported with currencyID="JO"
            round=functools.partial(float_round, precision_digits=JO_MAX_DP),
            is_zero=functools.partial(float_is_zero, precision_digits=JO_MAX_DP),
            rounding=10**-JO_MAX_DP,
            decimal_places=JO_MAX_DP,
        )
        vals['base_lines'] = self._l10n_jo_get_base_lines(invoice, vals['currency_9_dp'])
        for base_line in vals['base_lines']:
            base_line['_ubl_values'] = {}
        vals['base_lines_edi_ids'] = self._l10n_jo_get_base_lines_edi_ids(vals)
        return vals

    def _l10n_jo_get_base_lines(self, invoice, currency_9_dp):
        """ Compute the base lines of the invoice. In Jordan, because the web-service has absolutely no tolerance,
        what we do is: use round per line with 9 decimals (yes!)
        """
        base_amls, epd_amls, cash_rounding_amls, _other_amls = invoice.line_ids.partitioned(
            lambda line: line.display_type == 'product',
            lambda line: line.display_type == 'epd',
            lambda line: line.display_type == 'rounding' and not line.tax_repartition_line_id,
        )
        base_lines = [invoice._prepare_product_base_line_for_taxes_computation(line) for line in base_amls]
        base_lines += [invoice._prepare_epd_base_line_for_taxes_computation(line) for line in epd_amls]
        base_lines += [invoice._prepare_cash_rounding_base_line_for_taxes_computation(line) for line in cash_rounding_amls]

        AccountTax = self.env['account.tax']
        for base_line in base_lines:
            base_line['currency_id'] = currency_9_dp
            AccountTax._add_tax_details_in_base_line(base_line, base_line['record'].company_id, 'round_per_line')

        # Round to 9 decimals
        AccountTax._round_base_lines_tax_details(base_lines, company=invoice.company_id)

        # raw_total_* values need to calculated with `round_globally` because these values should not be rounded per line
        # However, taxes need to be calculated with `round_per_line` so that _round_base_lines_tax_details does not
        # end up generating lines taxes using unrounded base amounts
        new_base_lines = [base_line.copy() for base_line in base_lines]
        for base_line, new_base_line in zip(base_lines, new_base_lines):
            AccountTax._add_tax_details_in_base_line(new_base_line, new_base_line['record'].company_id, 'round_globally')
            for key in [
                'raw_total_excluded_currency',
                'raw_total_excluded',
                'raw_total_included_currency',
                'raw_total_included',
            ]:
                base_line['tax_details'][key] = new_base_line['tax_details'][key]

        return base_lines

    def _l10n_jo_get_base_lines_edi_ids(self, vals):
        """ The lines of a credit note reference the ones of the reversed invoice: map the index of each line of the
        credit note to the index of the matching line of the invoice.
        """
        base_lines_edi_ids = {}
        invoice = vals['invoice']
        if not invoice.reversed_entry_id:
            return base_lines_edi_ids

        DecimalPrecision = self.env['decimal.precision']
        reversed_base_lines = self._l10n_jo_get_base_lines(invoice.reversed_entry_id, vals['currency_9_dp'])
        invoice_edi_id_x_base_line = dict(enumerate(reversed_base_lines, 1))
        overflow_edi_id = len(invoice_edi_id_x_base_line) + 1

        refund_base_lines = filter(lambda line: not self._ubl_is_early_payment_base_line(line), vals['base_lines'])
        for line_idx, refund_base_line in enumerate(refund_base_lines, 1):
            matching_edi_ids = [
                line_id for line_id, base_line in invoice_edi_id_x_base_line.items()
                if base_line['product_id'] == refund_base_line['product_id']
                and float_compare(base_line['price_unit'], refund_base_line['price_unit'], precision_digits=DecimalPrecision.precision_get('Product Price')) == 0
                and float_compare(base_line['discount'], refund_base_line['discount'], precision_digits=DecimalPrecision.precision_get('Discount')) == 0
                and float_compare(base_line['quantity'], refund_base_line['quantity'], precision_digits=DecimalPrecision.precision_get('Product Unit')) >= 0
            ]

            if matching_edi_ids:
                edi_id = min(matching_edi_ids, key=lambda line_id: invoice_edi_id_x_base_line[line_id]['quantity'])
                base_lines_edi_ids[line_idx] = edi_id
                invoice_edi_id_x_base_line.pop(edi_id)
            else:
                base_lines_edi_ids[line_idx] = overflow_edi_id
                overflow_edi_id += 1
        return base_lines_edi_ids

    def _export_document_node_constraints(self, vals):
        # EXTENDS account.edi.ubl
        constraints = super()._export_document_node_constraints(vals)
        invoice = vals['invoice']
        constraints.update(self._invoice_constraints_common(invoice))
        constraints.update({
            'ubl20_supplier_name_required': self._check_required_fields(vals['supplier'], 'name'),
            'ubl20_customer_name_required': self._check_required_fields(vals['customer'].commercial_partner_id, 'name'),
            'ubl20_invoice_name_required': self._check_required_fields(invoice, 'name'),
            'ubl20_invoice_date_required': self._check_required_fields(invoice, 'invoice_date'),
        })
        return constraints

    # -------------------------------------------------------------------------
    # EXPORT: Helpers
    # -------------------------------------------------------------------------

    def _l10n_jo_amount_node(self, amount):
        # Every amount is formatted with at least 3 decimals and at most 9 decimals, with the 'JO' currency.
        return {
            '_text': FloatFmt(amount, 3, max_dp=JO_MAX_DP),
            'currencyID': 'JO',
        }

    def _get_tax_category_code(self, customer, supplier, tax):
        if tax and tax._l10n_jo_is_exempt_tax():
            return "Z"
        if tax and tax.amount:
            return "S"
        return "O"

    def _l10n_jo_tax_grouping_key(self, base_line, tax_data, vals):
        tax = tax_data and tax_data['tax']
        return {
            'tax_category_code': self._get_tax_category_code(vals['customer'].commercial_partner_id, vals['supplier'], tax),
            'amount': tax.amount if tax and not tax.has_negative_factor else 0.0,
            'amount_type': tax.amount_type if tax else 'percent',
        }

    def _l10n_jo_get_line_amounts(self, base_line, vals):
        """ In JO, because of the precision requirements, we first compute an exact
        gross unit price, rounded to 9 decimals, and then use it to compute the discount amounts.
        """
        currency_9_dp = vals['currency_9_dp']
        discount_factor = 1 - (base_line['discount'] / 100.0)
        if discount_factor != 0.0:
            gross_subtotal = base_line['tax_details']['raw_total_excluded_currency'] / discount_factor
        else:
            gross_subtotal = base_line['currency_id'].round(base_line['price_unit'] * base_line['quantity'])

        # Start by getting a gross unit price rounded to 9 decimals
        gross_price_unit = currency_9_dp.round(gross_subtotal / base_line['quantity']) if base_line['quantity'] else 0.0
        # Then compute the gross subtotal from the rounded unit price
        gross_subtotal = currency_9_dp.round(gross_price_unit * base_line['quantity'])
        return {
            'gross_price_unit': gross_price_unit,
            'gross_subtotal': gross_subtotal,
            # Then compute the discount from the gross subtotal
            'discount_amount': gross_subtotal - base_line['tax_details']['total_excluded_currency'],
        }

    def _l10n_jo_get_tax_category_node(self, grouping_key):
        return {
            'cbc:ID': {
                '_text': grouping_key['tax_category_code'],
                'schemeID': 'UN/ECE 5305',
                'schemeAgencyID': '6',
            },
            'cbc:Percent': {'_text': grouping_key['amount']} if grouping_key['amount_type'] == 'percent' else None,
            'cac:TaxScheme': {
                'cbc:ID': {
                    '_text': 'VAT' if grouping_key['amount_type'] == 'percent' else 'OTH',
                    'schemeID': 'UN/ECE 5153',
                    'schemeAgencyID': '6',
                },
            },
        }

    def _sanitize_phone(self, raw):
        return re.sub(r'[^0-9]', '', raw or '')[:15]

    # -------------------------------------------------------------------------
    # EXPORT: Header nodes
    # -------------------------------------------------------------------------

    def _fill_document_values_invoice(self, vals):
        # EXTENDS account.edi.ubl
        super()._fill_document_values_invoice(vals)
        invoice = vals['invoice']
        document_node = vals['document_node']
        document_node['cbc:UUID'] = {'_text': invoice.l10n_jo_edi_uuid}
        document_node['cac:AdditionalDocumentReference'] = {
            'cbc:ID': {'_text': 'ICV'},
            'cbc:UUID': {'_text': invoice.id},
        }
        document_node['cac:AccountingCustomerParty']['cac:AccountingContact'] = {
            'cbc:Telephone': {'_text': self._sanitize_phone(invoice.partner_id.phone)},
        }
        document_node['cac:SellerSupplierParty'] = {
            'cac:Party': {
                'cac:PartyIdentification': {
                    'cbc:ID': {'_text': invoice.company_id.l10n_jo_edi_sequence_income_source},
                },
            },
        }

    def _ubl_add_profile_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_profile_id_node(vals)
        vals['document_node']['cbc:ProfileID']['_text'] = 'reporting:1.0'

    def _ubl_add_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_id_node(vals)
        invoice = vals['invoice']
        invoice._compute_l10n_jo_edi_uuid()
        vals['document_node']['cbc:ID']['_text'] = invoice.name.replace('/', '_')

    def _ubl_add_due_date_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_due_date_node(vals)
        vals['document_node']['cbc:DueDate']['_text'] = None

    def _ubl_add_invoice_type_code_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_invoice_type_code_node(vals)
        invoice = vals['invoice']
        vals['document_node']['cbc:InvoiceTypeCode'] = {
            '_text': "381" if invoice.move_type == 'out_refund' else "388",
            'name': invoice._get_invoice_scope_code() + invoice._get_invoice_payment_method_code() + invoice._get_invoice_tax_payer_type_code(),
        }

    def _ubl_add_notes_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_notes_nodes(vals)
        if narration := vals['invoice'].narration:
            vals['document_node']['cbc:Note'].append({'_text': html2plaintext(narration)})

    def _ubl_add_tax_currency_code_node(self, vals):
        # OVERRIDE account.edi.ubl
        vals['document_node']['cbc:TaxCurrencyCode'] = {'_text': vals['currency'].name}

    def _ubl_add_order_reference_node(self, vals):
        # OVERRIDE account.edi.ubl
        vals['document_node']['cac:OrderReference'] = None

    def _ubl_add_billing_reference_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_billing_reference_nodes(vals)
        if reversed_entry := vals['invoice'].reversed_entry_id:
            vals['document_node']['cac:BillingReference'].append({
                'cac:InvoiceDocumentReference': {
                    'cbc:ID': {'_text': (reversed_entry.name or '').replace('/', '_')},
                    'cbc:UUID': {'_text': reversed_entry.l10n_jo_edi_uuid},
                    'cbc:DocumentDescription': {'_text': FloatFmt(abs(reversed_entry.amount_total), 3, max_dp=JO_MAX_DP)},
                },
            })

    # -------------------------------------------------------------------------
    # EXPORT: Party nodes
    # -------------------------------------------------------------------------

    def _ubl_add_party_endpoint_id_node(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cbc:EndpointID'] = None

    def _ubl_add_party_identification_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cac:PartyIdentification'] = []

    def _ubl_add_accounting_customer_party_identification_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_accounting_customer_party_identification_nodes(vals)
        partner = vals['party_vals']['partner']
        vals['party_node']['cac:PartyIdentification'].append({
            'cbc:ID': {
                '_text': partner.vat if partner.vat and partner.vat != '/' else '',
                'schemeID': 'TN' if partner.country_code == 'JO' else 'PN',
            },
        })

    def _ubl_add_party_name_node(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cac:PartyName'] = None

    def _ubl_get_partner_address_node(self, vals, partner):
        # OVERRIDE account.edi.ubl
        return {
            'cbc:PostalZone': {'_text': partner.zip},
            'cbc:CountrySubentityCode': {'_text': partner.state_id.code},
            'cac:Country': {
                'cbc:IdentificationCode': {'_text': partner.country_id.code},
            },
        }

    def _ubl_add_party_tax_scheme_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cac:PartyTaxScheme'] = [{
            'cbc:CompanyID': {'_text': vals['party_vals']['partner'].vat},
            'cac:TaxScheme': {
                'cbc:ID': {'_text': 'VAT'},
            },
        }]

    def _ubl_add_party_legal_entity_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cac:PartyLegalEntity'] = [{
            'cbc:RegistrationName': {'_text': vals['party_vals']['partner'].name},
        }]

    def _ubl_add_party_contact_node(self, vals):
        # OVERRIDE account.edi.ubl
        vals['party_node']['cac:Contact'] = None

    def _ubl_add_delivery_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        vals['document_node']['cac:Delivery'] = []

    # -------------------------------------------------------------------------
    # EXPORT: Payment nodes
    # -------------------------------------------------------------------------

    def _ubl_add_payment_means_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        nodes = vals['document_node']['cac:PaymentMeans'] = []
        invoice = vals['invoice']
        if invoice.move_type == 'out_refund':
            nodes.append({
                'cbc:PaymentMeansCode': {
                    '_text': 10,
                    'listID': "UN/ECE 4461",
                },
                'cbc:InstructionNote': {
                    '_text': (invoice.ref or '').replace('/', '_'),
                },
            })

    # -------------------------------------------------------------------------
    # EXPORT: Amount nodes
    # -------------------------------------------------------------------------

    def _ubl_add_allowance_charge_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        # In JoFotara, there is only one document-level AllowanceCharge, which is a *recap* of the line discounts.
        discount_amount = sum(
            self._l10n_jo_get_line_amounts(base_line, vals)['discount_amount']
            for base_line in vals['base_lines']
        )
        vals['document_node']['cac:AllowanceCharge'] = [{
            'cbc:ChargeIndicator': {'_text': 'false'},
            'cbc:AllowanceChargeReason': {'_text': 'discount'},
            'cbc:Amount': self._l10n_jo_amount_node(discount_amount),
        }]

    def _ubl_add_tax_totals_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        document_node = vals['document_node']
        document_node['cac:TaxTotal'] = []
        document_node['cac:WithholdingTaxTotal'] = []
        invoice = vals['invoice']

        # Tax unregistered companies should have no tax values
        if invoice.company_id.l10n_jo_edi_taxpayer_type == 'income':
            return

        # In the document-level tax total, we only report general (not special) taxes
        def grouping_function(base_line, tax_data):
            if tax_data and tax_data['tax'].amount_type == 'fixed':
                return None
            return self._l10n_jo_tax_grouping_key(base_line, tax_data, vals)

        AccountTax = self.env['account.tax']
        base_lines_aggregated_values = AccountTax._aggregate_base_lines_tax_details(vals['base_lines'], grouping_function)
        values_per_grouping_key = AccountTax._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        values_per_grouping_key = {k: v for k, v in values_per_grouping_key.items() if k}

        document_node['cac:TaxTotal'].append({
            'cbc:TaxAmount': self._l10n_jo_amount_node(sum(values['tax_amount_currency'] for values in values_per_grouping_key.values())),
            # Only credit notes should have tax subtotals
            'cac:TaxSubtotal': [
                {
                    'cbc:TaxableAmount': self._l10n_jo_amount_node(values['base_amount_currency']),
                    'cbc:TaxAmount': self._l10n_jo_amount_node(values['tax_amount_currency']),
                    'cac:TaxCategory': self._l10n_jo_get_tax_category_node(grouping_key),
                }
                for grouping_key, values in values_per_grouping_key.items()
            ] if invoice._is_sales_refund() else None,
        })

    def _ubl_add_legal_monetary_total_node(self, vals):
        # OVERRIDE account.edi.ubl
        invoice = vals['invoice']
        allowance_total_amount = 0.0
        tax_exclusive_amount = 0.0
        for base_line in vals['base_lines']:
            line_amounts = self._l10n_jo_get_line_amounts(base_line, vals)
            # The document-level AllowanceTotalAmount is an aggregation of the lines' discounts.
            allowance_total_amount += line_amounts['discount_amount']
            # The tax exclusive amount is the sum of the lines' gross amounts (before discount)
            tax_exclusive_amount += line_amounts['gross_subtotal']

        AccountTax = self.env['account.tax']
        base_lines_aggregated_values = AccountTax._aggregate_base_lines_tax_details(vals['base_lines'], lambda base_line, tax_data: True)
        values_per_grouping_key = AccountTax._aggregate_base_lines_aggregated_values(base_lines_aggregated_values)
        tax_inclusive_amount = tax_exclusive_amount - allowance_total_amount + sum(
            values['tax_amount_currency']
            for grouping_key, values in values_per_grouping_key.items()
            if grouping_key
        )

        vals['document_node']['cac:LegalMonetaryTotal'] = {
            'cbc:TaxExclusiveAmount': self._l10n_jo_amount_node(tax_exclusive_amount),
            'cbc:TaxInclusiveAmount': self._l10n_jo_amount_node(tax_inclusive_amount),
            'cbc:AllowanceTotalAmount': self._l10n_jo_amount_node(allowance_total_amount),
            'cbc:PrepaidAmount': self._l10n_jo_amount_node(0.0) if invoice._is_sales_refund() else None,
            'cbc:PayableAmount': self._l10n_jo_amount_node(tax_inclusive_amount),
        }

    # -------------------------------------------------------------------------
    # EXPORT: Line nodes
    # -------------------------------------------------------------------------

    def _ubl_should_export_early_payment_discount_as_line(self, vals):
        # EXTENDS account.edi.ubl
        return False

    def _ubl_add_line_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_id_node(vals)
        line_idx = vals['line_vals']['index']
        vals['line_node']['cbc:ID']['_text'] = vals['base_lines_edi_ids'].get(line_idx, line_idx)

    def _ubl_add_line_invoiced_quantity_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_invoiced_quantity_node(vals)
        vals['line_node']['cbc:InvoicedQuantity']['unitCode'] = 'PCE'

    def _ubl_add_line_extension_amount_node(self, vals, in_foreign_currency=True):
        # OVERRIDE account.edi.ubl
        base_line = vals['line_vals']['base_line']
        vals['line_node']['cbc:LineExtensionAmount'] = self._l10n_jo_amount_node(base_line['tax_details']['total_excluded_currency'])

    def _ubl_add_line_tax_totals_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_tax_totals_nodes(vals)
        base_line = vals['line_vals']['base_line']

        # Tax unregistered companies should have no tax values
        if base_line['record'].move_id.company_id.l10n_jo_edi_taxpayer_type == 'income':
            return

        aggregated_tax_details = self.env['account.tax']._aggregate_base_line_tax_details(
            base_line,
            lambda base_line, tax_data: self._l10n_jo_tax_grouping_key(base_line, tax_data, vals),
        )
        vals['line_node']['cac:TaxTotal'].append({
            # This contains the total amount of general (percent) taxes
            'cbc:TaxAmount': self._l10n_jo_amount_node(sum(
                values['tax_amount_currency']
                for grouping_key, values in aggregated_tax_details.items()
                if grouping_key and grouping_key['amount_type'] == 'percent'
            )),
            'cbc:RoundingAmount': self._l10n_jo_amount_node(base_line['tax_details']['total_included_currency']),
            'cac:TaxSubtotal': [
                {
                    # Always report the line's tax-excluded total as base amount, even if it isn't the base of the tax
                    # (e.g. if there is first a fixed tax and then a percent tax). This is required by the JoFotara spec.
                    'cbc:TaxableAmount': self._l10n_jo_amount_node(base_line['tax_details']['total_excluded_currency']),
                    'cbc:TaxAmount': self._l10n_jo_amount_node(values['tax_amount_currency']),
                    'cac:TaxCategory': self._l10n_jo_get_tax_category_node(grouping_key),
                }
                for grouping_key, values in aggregated_tax_details.items()
                if grouping_key
            ],
        })

    def _ubl_add_line_item_name_description_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_item_name_description_nodes(vals)
        vals['item_node']['cbc:Description'] = None

    def _ubl_add_line_item_commodity_classification_nodes(self, vals):
        # OVERRIDE account.edi.ubl
        vals['item_node']['cac:CommodityClassification'] = []

    def _ubl_add_line_item_classified_tax_category_nodes(self, vals, in_foreign_currency=True):
        # OVERRIDE account.edi.ubl
        # No InvoiceLine/Item/ClassifiedTaxCategory in Jordan
        vals['item_node']['cac:ClassifiedTaxCategory'] = []

    def _ubl_add_line_price_node(self, vals, in_foreign_currency=True):
        # OVERRIDE account.edi.ubl
        # The line-level AllowanceCharge is added to the Price node.
        line_amounts = self._l10n_jo_get_line_amounts(vals['line_vals']['base_line'], vals)
        vals['line_node']['cac:Price'] = {
            'cbc:PriceAmount': self._l10n_jo_amount_node(line_amounts['gross_price_unit']),
            'cac:AllowanceCharge': {
                'cbc:ChargeIndicator': {'_text': 'false'},
                'cbc:AllowanceChargeReason': {'_text': 'DISCOUNT'},
                'cbc:Amount': self._l10n_jo_amount_node(abs(line_amounts['discount_amount'])),
            },
        }
