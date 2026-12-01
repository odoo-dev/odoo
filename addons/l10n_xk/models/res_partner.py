import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_XK_VAT_RE = re.compile(r'^3\d{8}$')
_XK_FN_RE = re.compile(r'^(81\d{7}|6\d{8}|[12]\d{9})$')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def check_vat_xk(self, vat):
        """Kosovo VAT number: 9 digits starting with 3."""
        return bool(_XK_VAT_RE.match(vat))

    l10n_xk_fiscal_number = fields.Char(
        string='Fiscal Number',
        help='Kosovo fiscal number. For businesses: 9 digits starting with 81 or 6. '
             'For individuals: 10 digits starting with 1 or 2.',
    )

    @api.constrains('l10n_xk_fiscal_number', 'country_id')
    def _check_l10n_xk_fiscal_number(self):
        xk = self.env.ref('base.xk', raise_if_not_found=False)
        for partner in self:
            if not partner.l10n_xk_fiscal_number or partner.country_id != xk:
                continue
            fn = partner.l10n_xk_fiscal_number.strip()
            valid = (
                (len(fn) == 9 and re.fullmatch(r'(81|6)\d*', fn))
                or (len(fn) == 10 and re.fullmatch(r'[12]\d{9}', fn))
            )
            if not valid:
                raise ValidationError(_(
                    'The fiscal number "%(fn)s" is not valid for Kosovo. '
                    'It must be 9 digits starting with 81 or 6 (business), '
                    'or 10 digits starting with 1 or 2 (personal).',
                    fn=fn,
                ))

    @api.model
    def _commercial_fields(self):
        return super()._commercial_fields() + ['l10n_xk_fiscal_number']
