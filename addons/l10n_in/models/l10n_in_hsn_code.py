import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# ASCII digits only and no trailing newline, so that Python and SQL (see
# account.move.line._search_l10n_in_hsn_issue) classify codes the same way.
HSN_CODE_FORMAT_REGEX = re.compile(r'[0-9]{4}|[0-9]{6}|[0-9]{8}')
HSN_CODE_FORMAT_SQL_REGEX = '^([0-9]{4}|[0-9]{6}|[0-9]{8})$'
SAC_PREFIX = '99'
SAC_MAX_MIN_DIGITS = 6


class L10nInHsnCode(models.Model):
    """GST HSN (goods) and SAC (services) codes, as published by the GST portal.

    The master is loaded from data/l10n_in.hsn.code.csv in the post_init hook (see
    l10n_in/__init__.py) and is used to validate the HSN/SAC codes of products and
    invoice lines.
    """
    _name = 'l10n_in.hsn.code'
    _description = "HSN/SAC Code"
    _rec_name = 'code'
    _rec_names_search = ['code', 'name']
    _order = 'code'

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Description", required=True)
    active = fields.Boolean(default=True)

    _code_uniq = models.Constraint(
        'UNIQUE(code)',
        "This HSN/SAC code already exists.",
    )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for hsn_code in self:
            hsn_code.display_name = f"{hsn_code.code} - {hsn_code.name}"

    @api.constrains('code')
    def _check_code(self):
        for hsn_code in self:
            code = hsn_code.code
            if not HSN_CODE_FORMAT_REGEX.fullmatch(code) or (len(code) == 8 and code.startswith(SAC_PREFIX)):
                raise ValidationError(self.env._(
                    "The HSN/SAC code %(code)s is invalid: it must have 4, 6 or 8 digits, "
                    "and SAC codes (starting with 99) at most 6 digits.",
                    code=code,
                ))

    # -------------------------------------------------------------------------
    # Classification helpers (shared by the invoice banner, the product warning,
    # the journal item issue and the GSTR-1 check)
    # -------------------------------------------------------------------------

    @api.model
    def _l10n_in_get_max_digit_setting(self):
        return max((int(company.l10n_in_hsn_code_digit or 0) for company in self.env.companies), default=0)

    @api.model
    def _l10n_in_get_min_digits(self, code, digit_setting):
        """Return the minimum number of digits required for `code`.

        :param code: the raw HSN/SAC code
        :param digit_setting: the company's l10n_in_hsn_code_digit ('4', '6', '8' or False)
        :return: int(digit_setting or 0), capped at 6 for SAC codes (starting with 99)
        """
        min_digits = int(digit_setting or 0)
        if code and code.startswith(SAC_PREFIX):
            return min(min_digits, SAC_MAX_MIN_DIGITS)
        return min_digits

    @api.model
    def _l10n_in_has_invalid_digits(self, code, digit_setting):
        """Return whether a non-empty raw `code` is malformed (not 4, 6 or 8 digits) or
        shorter than the minimum required by `digit_setting`.
        """
        return (
            not HSN_CODE_FORMAT_REGEX.fullmatch(code)
            or len(code) < self._l10n_in_get_min_digits(code, digit_setting)
        )

    @api.model
    def _l10n_in_get_codes_not_in_master(self, codes):
        """Return the subset of `codes` that are not active codes of the master.

        Archived codes count as absent. Makes at most one query.
        """
        codes = {code for code in codes if code}
        if not codes:
            return set()
        found = self.with_context(active_test=True).search_fetch([('code', 'in', list(codes))], ['code'])
        return codes - set(found.mapped('code'))

    @api.model
    def _l10n_in_get_hsn_issues(self, code_by_key, digit_setting_by_key):
        """Classify raw HSN/SAC codes.

        :param code_by_key: {key: raw code}, e.g. {line_id: line.l10n_in_hsn_code}
        :param digit_setting_by_key: {key: l10n_in_hsn_code_digit of the company of that key}
        :return: {key: 'missing' | 'invalid' | False}:
            - 'missing': the code is empty (False, None or '');
            - 'invalid': the code is not made of 4, 6 or 8 digits, is shorter than the
              company minimum (capped at 6 for SAC codes), or is not an active code of the master;
            - False: the code is valid.
            The master is queried once for the whole batch.
        """
        issues = {}
        to_lookup = {}
        for key, code in code_by_key.items():
            if not code:
                issues[key] = 'missing'
            elif self._l10n_in_has_invalid_digits(code, digit_setting_by_key.get(key)):
                issues[key] = 'invalid'
            else:
                to_lookup[key] = code
        codes_not_in_master = self._l10n_in_get_codes_not_in_master(to_lookup.values())
        for key, code in to_lookup.items():
            issues[key] = 'invalid' if code in codes_not_in_master else False
        return issues
