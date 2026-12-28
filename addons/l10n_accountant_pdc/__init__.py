# Part of Odoo. See LICENSE file for full copyright and licensing details.
from . import models
from . import wizard


def _l10n_accountant_pdc_post_init(env):
    payments = env['account.payment'].search([
        ('move_id', '!=', False),
        '|', ('l10n_latam_new_check_ids', '!=', False), ('l10n_latam_move_check_ids', '!=', False),
    ])
    for payment in payments:
        checks = payment.l10n_latam_new_check_ids | payment.l10n_latam_move_check_ids
        liquidity_lines = payment._seek_for_lines()[0]
        # Older payments may hold several checks on a single line: those can't be linked.
        if len(liquidity_lines) == len(checks):
            for line, check in zip(liquidity_lines.sorted('id'), checks.sorted('id')):
                line.l10n_pdc_check_id = check
