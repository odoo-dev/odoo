from odoo import Command, models


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    def _generate_template_attachments(self, res_ids, render_fields, render_results=None):
        """ Attach the BIR payment receipt instead of the standard one to the emails of PH customer receipts. """
        standard_report = self.env.ref('account.action_report_payment_receipt', raise_if_not_found=False)
        bir_report = self.env.ref('l10n_ph.action_report_bir_payment_receipt', raise_if_not_found=False)
        if (
            self.model != 'account.payment'
            or 'report_template_ids' not in render_fields
            or not standard_report
            or not bir_report
            or standard_report not in self.report_template_ids
        ):
            return super()._generate_template_attachments(res_ids, render_fields, render_results=render_results)

        bir_payments = self.env['account.payment'].browse([res_id for res_id in res_ids if res_id]).filtered(
            lambda payment: payment._l10n_ph_is_bir_payment_receipt(),
        )
        if not bir_payments:
            return super()._generate_template_attachments(res_ids, render_fields, render_results=render_results)

        bir_payment_ids = set(bir_payments.ids)
        other_res_ids = [res_id for res_id in res_ids if res_id not in bir_payment_ids]
        render_results = super()._generate_template_attachments(other_res_ids, render_fields, render_results=render_results)
        # Same template, with the BIR receipt in place of the standard one; the template record itself is left as is.
        bir_template = self.new({
            'report_template_ids': [Command.set(((self.report_template_ids - standard_report) | bir_report).ids)],
        }, origin=self)
        return super(MailTemplate, bir_template)._generate_template_attachments(
            bir_payments.ids, render_fields, render_results=render_results,
        )
