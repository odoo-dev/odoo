from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain


class AccountDocumentTaxMixin(models.AbstractModel):
    """ Apply a tax on most of the lines of a business document at once, e.g. a withholding decided for the whole
    document. The taxes to propose are given by the localizations, see '_get_document_tax_domain'.

    A line carries at most one of these document-wide taxes. A line whose product taxes contain one is an 'item' line:
    it carries its own document-wide tax and is never touched. The other lines are 'eligible'.
    The product taxes are not mapped by the fiscal position: a document-wide tax added by the fiscal position (e.g. a
    withholding) is not specific to the product.
    """
    _name = 'account.document.tax.mixin'
    _description = "Document-wide Tax Mixin"

    # The field of the document lines, having a 'product_id' and a 'tax_ids' fields.
    _document_tax_lines_field = None

    company_id = fields.Many2one('res.company')
    document_tax_domain = fields.Json(compute='_compute_document_tax_domain')
    document_tax_id = fields.Many2one(comodel_name='account.tax', compute='_compute_document_tax_id')

    @api.depends('company_id')
    def _compute_document_tax_domain(self):
        for document in self:
            domain = document._get_document_tax_type_tax_use() and document._get_document_tax_domain()
            document.document_tax_domain = domain is not None and list(
                Domain(self.env['account.tax']._check_company_domain(document.company_id or self.env.company))
                & Domain(domain)
            )

    @api.depends(lambda self: (self._document_tax_lines_field and [
        'document_tax_domain',
        f'{self._document_tax_lines_field}.product_id',
        f'{self._document_tax_lines_field}.tax_ids',
    ]) or [])
    def _compute_document_tax_id(self):
        for document in self:
            document.document_tax_id = document._get_document_tax_current(document._get_document_tax_lines())

    # -------------------------------------------------------------------------
    # HOOKS
    # -------------------------------------------------------------------------

    def _get_document_tax_type_tax_use(self):
        """ Return 'sale' or 'purchase' depending on the document, or None if it can't have document-wide taxes. """

    def _get_document_tax_domain(self):
        """ Hook for the localizations to propose to apply a tax on most of the lines of the document at once.
        A line carries at most one of these taxes.

        :return: The domain of the taxes to propose, or None to not propose the feature.
        """

    def _get_document_tax_lines_domain(self):
        """ Return the domain of the lines on which a document-wide tax can be applied. """
        return []

    def _is_document_tax_editable(self):
        """ Return whether the document-wide tax can still be changed. """
        return True

    # -------------------------------------------------------------------------
    # BUSINESS METHODS
    # -------------------------------------------------------------------------

    def _get_document_tax_lines(self):
        """ Return the lines on which a document-wide tax can be applied. """
        return self[self._document_tax_lines_field].filtered_domain(self._get_document_tax_lines_domain())

    def _get_document_tax_lines_per_tax(self, lines):
        """ Split the lines of the document for a document-wide tax.

        :param lines:   Lines of the document.
        :return:        A tuple (eligible lines, dict document-wide tax (saved record) -> eligible lines carrying it).
        """
        self.ensure_one()
        domain = self.document_tax_domain
        product_taxes_field = 'taxes_id' if self._get_document_tax_type_tax_use() == 'sale' else 'supplier_taxes_id'
        eligible_lines = lines.filtered(lambda line: not (
            line.product_id.sudo()[product_taxes_field]
            ._filter_taxes_by_company(line.company_id)
            .filtered_domain(domain)
        ))
        lines_per_tax = defaultdict(lines.browse)
        for line in eligible_lines:
            for tax in line.tax_ids.filtered_domain(domain):
                lines_per_tax[tax._origin] |= line
        return eligible_lines, dict(lines_per_tax)

    def _get_document_tax_current(self, lines):
        """ Return the document-wide tax carried by the eligible lines if they all carry the same one. """
        self.ensure_one()
        if not self.document_tax_domain:
            return self.env['account.tax']
        _eligible_lines, lines_per_tax = self._get_document_tax_lines_per_tax(lines)
        if len(lines_per_tax) != 1:
            return self.env['account.tax']
        return next(iter(lines_per_tax)).with_env(self.env)

    def apply_document_tax(self, tax_id):
        """ Apply a document-wide tax on the lines of the document. Called by the 'document_tax_selector' widget.

        * Without tax, the document-wide taxes are removed from the eligible lines.
        * Otherwise, the tax replaces the document-wide taxes of the eligible lines carrying one, or it is added on
          all the eligible lines if none carries one. This way, the lines from which the user removed the
          document-wide tax are left untouched when changing it.

        :param tax_id: The id of the tax to apply, or False to remove the document-wide taxes.
        """
        self.ensure_one()
        if not self.document_tax_domain or not self._is_document_tax_editable():
            raise UserError(self.env._("A tax can only be applied on all the lines of a draft document."))
        tax = self.env['account.tax'].browse(tax_id)
        if tax and not tax.filtered_domain(self.document_tax_domain):
            raise UserError(self.env._("The tax '%s' can't be applied on all the lines of this document.", tax.name))

        lines = self._get_document_tax_lines()
        eligible_lines, lines_per_tax = self._get_document_tax_lines_per_tax(lines)
        applied_taxes = self.env['account.tax'].union(lines_per_tax)
        lines_with_applied_taxes = lines.browse().union(lines_per_tax.values())
        if not tax:
            lines_with_applied_taxes.tax_ids = [Command.unlink(applied_tax.id) for applied_tax in applied_taxes]
        else:
            (lines_with_applied_taxes or eligible_lines).tax_ids = [
                *(Command.unlink(applied_tax.id) for applied_tax in applied_taxes - tax),
                Command.link(tax.id),
            ]

    def _apply_document_tax_on_new_lines(self, new_lines):
        """ Give the document-wide tax carried by the saved lines to new lines (or lines whose product changed),
        replacing the document-wide taxes they got otherwise (e.g. from the fiscal position). The lines not saved yet
        are ignored as their taxes may be computed at the same time.

        :param new_lines: Lines of the document whose taxes have just been computed. They may not be in the lines of
                          the document yet (precompute).
        """
        self.ensure_one()
        if not self.document_tax_domain:
            return
        new_lines = new_lines.filtered_domain(self._get_document_tax_lines_domain())
        if not new_lines:
            return
        lines = self._get_document_tax_lines()
        tax = self._get_document_tax_current(lines.filtered(lambda line: line._origin) - new_lines)
        if not tax:
            return
        eligible_lines, _lines_per_tax = self._get_document_tax_lines_per_tax(new_lines)
        for line in eligible_lines:
            taxes = line.tax_ids._origin
            line.tax_ids = taxes - taxes.filtered_domain(self.document_tax_domain) | tax
