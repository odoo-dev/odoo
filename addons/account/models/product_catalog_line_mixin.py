# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict

from odoo import models


class ProductCatalogLineMixin(models.AbstractModel):
    _inherit = 'product.catalog.line.mixin'

    def _consider_in_catalog(self, parent_record, *, section_id=None, **kwargs) -> bool:
        # Only consider the lines in the current section (if any)
        return super()._consider_in_catalog(parent_record, **kwargs) and (
            not parent_record._has_sections() or self._is_in_section(section_id)
        )

    def _is_in_section(self, section_id=None) -> bool:
        """Check if line belongs to given section or subsection in catalog."""
        self.ensure_one()

        section_id = section_id or self.env.context.get('section_id')
        if not section_id:
            # Line should not belong to any section.
            return not self.parent_id

        return self.browse(section_id)._is_line_in_section(self)

    def _get_product_catalog_lines_data(self, parent_record, **kwargs) -> dict:
        """Override of `product` to add the subtotal."""
        vals = super()._get_product_catalog_lines_data(parent_record, **kwargs)

        if parent_record._has_sections() and parent_record._show_prices():
            vals["subtotal"] = sum(self.mapped("price_subtotal"))

        return vals

    # TODO VFE make (sub)section mixin
    def _is_line_in_section(self, line):
        """Return whether the line is a direct or indirect child of the section."""
        self.ensure_one()
        is_direct_child = line.parent_id == self
        is_indirect_child = (
            self.display_type == "line_section"
            and line.parent_id
            and line.parent_id.display_type == "line_subsection"
            and line.parent_id.parent_id == self
        )
        return is_direct_child or is_indirect_child

    def _filter_section_lines(self, lines):
        """Return the lines of this section or subsection among all the lines of its document."""
        self.ensure_one()
        # Compute the parents missing from the cache, e.g. after an invalidation: computing them
        # drops the grouping kept below, see `_compute_parent_id`.
        lines.mapped('parent_id')
        cache_key = (self._name, '_filter_section_lines')
        grouped_ids, lines_by_section = self.env.cr.cache.get(cache_key, (None, None))
        # The ORM makes a new tuple of ids when lines are added, removed or read again.
        if grouped_ids is not lines._ids:
            lines_by_section = defaultdict(list)
            for line in lines:
                parent = line.parent_id
                if parent:
                    lines_by_section[parent.id].append(line.id)
                if (
                    parent.display_type == 'line_subsection'
                    and parent.parent_id.display_type == 'line_section'
                ):
                    lines_by_section[parent.parent_id.id].append(line.id)
            self.env.cr.cache[cache_key] = lines._ids, lines_by_section
        return self.browse(lines_by_section.get(self.id, ())).with_prefetch(lines._prefetch_ids)
