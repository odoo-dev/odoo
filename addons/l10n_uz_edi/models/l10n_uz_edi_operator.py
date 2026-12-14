from odoo import models


class L10n_Uz_EdiOperator(models.AbstractModel):
    """ Interface of an e-invoicing operator. An adapter module defines an AbstractModel
    'l10n_uz_edi.operator.<code>' inheriting from this one, where <code> is the value it adds to the
    l10n_uz_edi_operator selection, and implements every method below. """
    _name = 'l10n_uz_edi.operator'
    _description = "Uzbekistan e-invoicing operator adapter"

    def serialize(self, canonical_doc):
        """ Turn the canonical document of _l10n_uz_edi_build_canonical_document() into the operator payload. """
        raise NotImplementedError()

    def create_document(self, move, payload):
        """ Create the unsigned document at the operator and return its operator uid. """
        raise NotImplementedError()

    def get_signing_data(self, moves):
        """ Return the data to be signed with the EDS key of the user, per move. """
        raise NotImplementedError()

    def submit_signature(self, move, signature_b64, certificate_serial):
        """ Send the signature of the document of the move to the operator. """
        raise NotImplementedError()

    def delete_unsigned(self, move):
        """ Delete the document of the move at the operator while it is not signed yet. """
        raise NotImplementedError()

    def fetch_status(self, moves):
        """ Return the operator status of the documents of the moves. """
        raise NotImplementedError()

    def fetch_inbound(self, since):
        """ Return the documents received from suppliers since the given datetime. """
        raise NotImplementedError()

    def fetch_uom_reference(self):
        """ Return the state-approved units of measure. """
        raise NotImplementedError()
