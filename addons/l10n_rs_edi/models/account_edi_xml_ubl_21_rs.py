from odoo import models
from odoo.tools import html2plaintext
from odoo.tools.business_data import split_vat


class AccountEdiXmlUBL21RS(models.AbstractModel):
    """ Serbian CIUS of EN 16931 (SRBDT 2022) with its extension (SRBDT-EXT 2022), in UBL 2.1, as accepted by SEF
    (Sistem E-Faktura).

    The documents are sent directly to the SEF API (not through Peppol), so the format is built on the EN 16931 UBL
    binding and only adds the Serbian specifics.

    * Specification: https://www.efaktura.gov.rs (Specifikacija SRBDT-EXT EN16931)
    * EN 16931 validation artefacts: https://github.com/ConnectingEurope/eInvoicing-EN16931
    """
    _name = "account.edi.xml.ubl.rs"
    _inherit = 'account.edi.ubl_cen_en16931'
    _description = "UBL 2.1 (RS eFaktura)"

    def _export_invoice_filename(self, invoice):
        return f"{invoice.name.replace('/', '_')}_ubl_21.xml"

    def _init_invoice_export_values(self, invoice):
        # EXTENDS account.edi.ubl_cen_en16931
        vals = super()._init_invoice_export_values(invoice)
        AccountTax = self.env['account.tax']
        company = vals['company']
        # The tax and monetary totals nodes read the currencies under these keys.
        vals['currency_id'] = vals['currency']
        vals['company_currency'] = company.currency_id

        vals['base_lines'] = self._ubl_turn_emptying_taxes_as_new_base_lines(
            base_lines=vals['base_lines'],
            company=company,
            vals=vals,
        )
        vals['_ubl_values'] = {}
        for base_line in vals['base_lines']:
            base_line['_ubl_values'] = {}

        # Global rounding of the tax details, as done by account.edi.ubl_pint.
        AccountTax._round_raw_total_excluded(vals['base_lines'], company)
        AccountTax._round_raw_total_excluded(vals['base_lines'], company, in_foreign_currency=False)
        AccountTax._add_and_round_raw_gross_total_excluded_and_discount(vals['base_lines'], company)
        AccountTax._add_and_round_raw_gross_total_excluded_and_discount(vals['base_lines'], company, in_foreign_currency=False)
        AccountTax._round_raw_gross_total_excluded_and_discount(vals['base_lines'], company)
        AccountTax._round_raw_gross_total_excluded_and_discount(vals['base_lines'], company, in_foreign_currency=False)
        return vals

    def _fill_document_values_credit_note(self, vals):
        # EXTENDS account.edi.ubl
        super()._fill_document_values_credit_note(vals)
        self._ubl_add_billing_reference_nodes(vals)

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
        vals['document_node']['cbc:CustomizationID']['_text'] = (
            'urn:cen.eu:en16931:2017#compliant#urn:mfin.gov.rs:srbdt:2022#conformant#urn:mfin.gov.rs:srbdtext:2022'
        )

    def _ubl_add_invoice_type_code_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_invoice_type_code_node(vals)
        if self._is_document(vals, 'invoice'):
            vals['document_node']['cbc:InvoiceTypeCode']['_text'] = 380

    def _ubl_add_credit_note_type_code_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_credit_note_type_code_node(vals)
        if self._is_document(vals, 'credit_note'):
            vals['document_node']['cbc:CreditNoteTypeCode']['_text'] = 381

    def _ubl_add_notes_nodes(self, vals):
        # EXTENDS account.edi.ubl_cen_en16931
        # Invoice note (BT-22): the terms and conditions, capped to 1024 characters by EN 16931.
        super()._ubl_add_notes_nodes(vals)
        if self._is_document(vals, 'invoice', 'credit_note') and (narration := vals['invoice'].narration):
            vals['document_node']['cbc:Note'].append({'_text': html2plaintext(narration)[:1024]})

    def _ubl_add_document_currency_code_node(self, vals):
        # EXTENDS account.edi.ubl
        self._ubl_add_document_currency_code_node_foreign_currency(vals)

    def _ubl_add_tax_currency_code_node(self, vals):
        # EXTENDS account.edi.ubl
        # [BR-53] When the VAT accounting currency (BT-6) differs from the invoice currency, the VAT total amount in
        # accounting currency (BT-111) is exported as a second TaxTotal (see '_ubl_tax_totals_node_grouping_key').
        if vals['currency'] != vals['company'].currency_id:
            self._ubl_add_tax_currency_code_node_company_currency(vals)
        else:
            self._ubl_add_tax_currency_code_node_empty(vals)

    def _ubl_add_buyer_reference_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_buyer_reference_node(vals)
        vals['document_node']['cbc:BuyerReference']['_text'] = vals['customer'].commercial_partner_id.ref or None

    def _ubl_add_invoice_period_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # Value added tax point date code (BT-8): SEF expects '0' on credit notes, the tax point being the one of the
        # corrected invoice.
        super()._ubl_add_invoice_period_nodes(vals)
        if self._is_document(vals, 'invoice', 'credit_note'):
            invoice = vals['invoice']
            vals['document_node']['cac:InvoicePeriod'] = {
                'cbc:DescriptionCode': {
                    '_text': '0' if invoice.move_type == 'out_refund' else invoice.l10n_rs_tax_date_obligations_code,
                },
            }

    def _ubl_add_billing_reference_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # PRECEDING INVOICE REFERENCE (BG-3): the corrected invoice (BT-25) and its issue date (BT-26).
        super()._ubl_add_billing_reference_nodes(vals)
        if self._is_document(vals, 'credit_note') and (reversed_entry := vals['invoice'].reversed_entry_id):
            vals['document_node']['cac:BillingReference'].append({
                'cac:InvoiceDocumentReference': {
                    'cbc:ID': {'_text': reversed_entry.name},
                    'cbc:IssueDate': {'_text': reversed_entry.invoice_date},
                },
            })

    # -------------------------------------------------------------------------
    # EXPORT: Party nodes
    # -------------------------------------------------------------------------

    def _ubl_add_party_endpoint_id_node(self, vals):
        # EXTENDS account.edi.ubl
        # Seller/Buyer electronic address (BT-34/BT-49): the PIB (Serbian tax number), scheme 9948.
        super()._ubl_add_party_endpoint_id_node(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        _vat_country, vat_number = split_vat(partner.vat, default_country_code='RS')
        vals['party_node']['cbc:EndpointID'].update({
            '_text': vat_number,
            'schemeID': '9948',
        })

    def _ubl_add_party_identification_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # SRBDT-EXT: the public funds beneficiary number (JBKJS) of the Serbian public sector parties.
        super()._ubl_add_party_identification_nodes(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        if partner.country_code == 'RS' and partner.l10n_rs_edi_public_funds:
            vals['party_node']['cac:PartyIdentification'].append({
                'cbc:ID': {'_text': f'JBKJS: {partner.l10n_rs_edi_public_funds}'},
            })

    def _ubl_add_party_tax_scheme_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # Seller/Buyer VAT identifier (BT-31/BT-48).
        super()._ubl_add_party_tax_scheme_nodes(vals)
        if self._need_party_tax_scheme_nodes(vals):
            self._ubl_add_party_tax_scheme_nodes_vat_gst(vals)

    def _ubl_add_party_legal_entity_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # Seller/Buyer legal registration identifier (BT-30/BT-47): the registration number (Maticni broj) assigned by
        # the Serbian Business Registers Agency.
        super()._ubl_add_party_legal_entity_nodes(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        vals['party_node']['cac:PartyLegalEntity'].append({
            'cbc:RegistrationName': {'_text': partner.name},
            'cbc:CompanyID': {'_text': partner.l10n_rs_edi_registration_number},
        })

    def _ubl_add_delivery_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # DELIVERY INFORMATION (BG-13) occurs at most once.
        super()._ubl_add_delivery_nodes(vals)
        document_node = vals['document_node']
        document_node['cac:Delivery'] = document_node['cac:Delivery'][0] if document_node['cac:Delivery'] else None

    def _ubl_get_delivery_node_from_delivery_address(self, vals):
        # EXTENDS account.edi.ubl
        # DELIVERY INFORMATION (BG-13): the actual delivery date (BT-72) and the deliver to address (BG-15).
        node = super()._ubl_get_delivery_node_from_delivery_address(vals)
        node['cac:DeliveryParty'] = None
        return node

    # -------------------------------------------------------------------------
    # EXPORT: Payment nodes
    # -------------------------------------------------------------------------

    def _ubl_add_payment_means_nodes(self, vals):
        # EXTENDS account.edi.ubl
        # PAYMENT INSTRUCTIONS (BG-16): credit transfer (30) to the company bank account when there is one.
        super()._ubl_add_payment_means_nodes(vals)
        if not self._is_document(vals, 'invoice', 'credit_note'):
            return

        invoice = vals['invoice']
        partner_bank = invoice.partner_bank_id
        if invoice.move_type == 'out_invoice' and partner_bank:
            payment_means_code, payment_means_name = 30, 'credit transfer'
        elif invoice.move_type == 'out_invoice':
            payment_means_code, payment_means_name = 'ZZZ', 'mutually defined'
        else:
            payment_means_code, payment_means_name = 57, 'standing agreement'

        vals['document_node']['cac:PaymentMeans'].append({
            'cbc:PaymentMeansCode': {
                '_text': payment_means_code,
                'name': payment_means_name,
            },
            'cbc:PaymentID': {'_text': invoice.payment_reference or invoice.name},
            'cac:PayeeFinancialAccount': (
                self._ubl_get_payment_means_payee_financial_account_node_from_partner_bank(vals, partner_bank)
                if partner_bank else None
            ),
        })

    # -------------------------------------------------------------------------
    # EXPORT: Tax nodes
    # -------------------------------------------------------------------------

    def _ubl_get_tax_subtotal_node(self, vals, tax_subtotal):
        # EXTENDS account.edi.ubl
        # [UBL-CR-499] The VAT rate is only expected on the TaxCategory, not on the TaxSubtotal.
        node = super()._ubl_get_tax_subtotal_node(vals, tax_subtotal)
        node['cbc:Percent']['_text'] = None
        return node

    def _ubl_tax_totals_node_grouping_key(self, base_line, tax_data, vals, currency):
        # EXTENDS account.edi.ubl_cen_en16931
        # [BR-53] The VAT total amount in accounting currency (BT-111) is a TaxTotal without TaxSubtotal.
        tax_total_keys = super()._ubl_tax_totals_node_grouping_key(base_line, tax_data, vals, currency)
        company_currency = vals['company'].currency_id
        if (
            tax_total_keys['tax_subtotal_key']
            and company_currency != vals['currency']
            and tax_total_keys['tax_subtotal_key']['currency'] == company_currency
        ):
            tax_total_keys['tax_subtotal_key'] = None
        return tax_total_keys

    # -------------------------------------------------------------------------
    # EXPORT: Line nodes
    # -------------------------------------------------------------------------

    def _ubl_add_line_quantity_unit_code_rs(self, vals, tag):
        # SEF uses H87 (piece) instead of C62 (one).
        quantity_node = vals['line_node'][tag]
        if quantity_node['unitCode'] == 'C62':
            quantity_node['unitCode'] = 'H87'

    def _ubl_add_line_invoiced_quantity_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_invoiced_quantity_node(vals)
        self._ubl_add_line_quantity_unit_code_rs(vals, 'cbc:InvoicedQuantity')

    def _ubl_add_line_credited_quantity_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_credited_quantity_node(vals)
        self._ubl_add_line_quantity_unit_code_rs(vals, 'cbc:CreditedQuantity')
