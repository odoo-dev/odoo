from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    l10n_ae_tdd_attachment_id = fields.Many2one(comodel_name='ir.attachment', string='Tax Data Document', copy=False)

    def _l10n_ae_get_moves_waiting_for_tdd(self, company):
        if company.peppol_eas != '0235':
            return self.env['account.move']

        return self.search([
            ('company_id', '=', company.id),
            ('move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')),
            ('peppol_message_uuid', '!=', False),
            ('l10n_ae_tdd_attachment_id', '=', False),
        ])
