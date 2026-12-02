# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models
from odoo.exceptions import UserError


class PosStripeTerminalWizard(models.TransientModel):
    _name = "pos.stripe.terminal.wizard"
    _description = "Select a Stripe Terminal to connect"

    payment_method_id = fields.Many2one("pos.payment.method", required=True)
    line_ids = fields.One2many("pos.stripe.terminal.wizard.line", "wizard_id")
    terminal_line_id = fields.Many2one("pos.stripe.terminal.wizard.line", string="Terminal", ui_domain="[('wizard_id', '=', id)]")

    def action_confirm(self):
        self.ensure_one()
        if self.terminal_line_id not in self.line_ids:
            raise UserError(self.env._("Select one of the discovered terminals."))
        self.payment_method_id.stripe_serial_number = self.terminal_line_id.serial_number


class PosStripeTerminalWizardLine(models.TransientModel):
    _name = "pos.stripe.terminal.wizard.line"
    _description = "Detected Stripe Terminal"

    wizard_id = fields.Many2one("pos.stripe.terminal.wizard", required=True, ondelete="cascade")
    name = fields.Char("Terminal ID", required=True)
    serial_number = fields.Char("Serial Number", required=True)