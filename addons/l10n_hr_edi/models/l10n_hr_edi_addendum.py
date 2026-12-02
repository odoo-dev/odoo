import logging

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.l10n_hr_edi.tools.api import (
    MojEracunServiceError,
    _mer_api_receive_document,
)

_logger = logging.getLogger(__name__)


class L10nHrEdiAddendum(models.Model):
    _name = 'l10n_hr_edi.addendum'
    _description = 'EDI and fiscalization information for Croatian electronic invoicing'

    move_id = fields.Many2one('account.move', required=True, ondelete='cascade', index=True)

    # EDI and fiscalization-specific fields
    invoice_sending_time = fields.Datetime(string="Time of invoicing")
    business_document_status = fields.Selection(
        selection=[
            ('0', 'APPROVED'),
            ('1', 'REJECTED'),
            ('2', 'PAYMENT_FULFILLED'),
            ('3', 'PAYMENT_PARTIALLY_FULLFILLED'),
            ('4', 'RECEIVING_CONFIRMED'),
            ('99', 'RECEIVED'),
            ('None', 'None')
        ],
        string='Business document status',
    )
    business_status_reason = fields.Char(
        string='Document rejection reason',
        default='None',
    )
    fiscalization_number = fields.Char(
        string='Invoice fiscalization number',
    )
    fiscalization_status = fields.Selection(
        selection=[
            ('0', "Successful"),
            ('1', "Unsuccessful"),
            ('2', "Pending"),
        ],
        string='Fiscalization status',
    )
    fiscalization_error = fields.Char(
        string='Error reported for fiscalization',
        default='None',
    )
    fiscalization_request = fields.Char(
        string='Fiscalization request ID',
    )
    fiscalization_channel_type = fields.Selection(
        selection=[
            ('0', "Delivered via EDI"),
            ('1', "Not delivered via EDI"),
        ],
        string='Delivery channel type',
        help="If delivery via EDI fails, the invoice is reported to tax authorities but has to be delivered to the client via other means (ex. e-mail)."
    )
    # Payment reporting
    currency_id = fields.Many2one(related='move_id.currency_id')
    payment_reported_amount = fields.Monetary(
        string="Payment amount already reported to Tax Authority",
        currency_field='currency_id',
        default=0.0,
    )
    payment_method_type = fields.Selection(
        selection=[
            ('T', 'Transakcijski račun'),  # Bank account
            ('O', 'Obračunsko plaćanje'),  # Settlement payment
            ('Z', 'Ostalo'),               # Other
        ],
        string='Payment Method Type',
        default='T',
    )
    # MojEracun integration fields
    mer_document_eid = fields.Char(string='MojEracun document ElectronicId')
    mer_document_status = fields.Selection(
        selection=[
            ('20', 'In validation'),
            ('30', 'Sent'),
            ('40', 'Delivered'),
            ('45', 'Canceled'),
            ('50', 'Unsuccessful'),
            ('70', 'Delivered (eReporting)'),
        ],
        string='MojEracun document status',
        help="MojEracun internal document status - to be validated and received by the customer.",
    )
    mer_signed_xml_archived = fields.Boolean(string='Signed XML archived')

    # -------------------------------------------------------------------------
    # ARCHIVE SIGNED XML
    # -------------------------------------------------------------------------

    _l10n_hr_mer_archive_signed_xml_cron_id = 'l10n_hr_edi.ir_cron_mer_archive_signed_xmls'
    _l10n_hr_mer_archive_signed_xml_precondition = Domain([
        ('mer_signed_xml_archived', '=', False),
        ('mer_document_eid', '!=', False),
        ('move_id.move_type', 'in', ['out_invoice', 'out_refund']),
        ('move_id.company_id.l10n_hr_mer_connection_state', '=', 'active'),
    ])

    def _l10n_hr_mer_archive_signed_xml(self):
        """ Download and archive the signed XML of the sent invoice. """
        self.ensure_one()
        company = self.move_id.company_id
        move = self.move_id.with_company(company)
        signed_xml = _mer_api_receive_document(company, move.l10n_hr_mer_document_eid)
        attachment = move.env["ir.attachment"].create({
            "name": f"{move.name.replace('/', '_')}_signed.xml",
            "raw": signed_xml,
            "type": "binary",
            "mimetype": "application/xml",
            "res_model": "account.move",
            "res_id": move.id,
            "description": f"Signed XML from MojEracun (ElectronicId: {move.l10n_hr_mer_document_eid})",
        })
        move.l10n_hr_edi_addendum_id.mer_signed_xml_archived = True
        move._message_log(
            body=move.env._(
                "Successfully archived signed XML for eRacun document (ElectroicId: %(eid)s)",
                eid=move.l10n_hr_mer_document_eid,
            ),
            attachment_ids=attachment.ids,
        )

    def _l10n_hr_mer_archive_signed_xml_error_handler(self, exception):
        if not isinstance(exception, (MojEracunServiceError, UserError)):
            raise exception
        message = exception.message if isinstance(exception, MojEracunServiceError) else exception
        _logger.error("Failed to archive signed XML for %s: %s", self.move_id.l10n_hr_mer_document_eid, message)
        # the record stays queued, it is recorded as a job error and retried later
