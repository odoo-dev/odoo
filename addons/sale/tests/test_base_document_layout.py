from odoo.tests import Form, tagged

from odoo.addons.sale.tests.common import SaleCommon


@tagged('post_install', '-at_install')
class TestSaleBaseDocumentLayout(SaleCommon):

    def test_quotation_preview_follows_wizard_layout(self):
        company = self.sale_order.company_id
        company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        company.report_tables_id = 'light'

        layout_form = Form(self.env['base.document.layout'].with_context(
            active_model='sale.order',
            active_id=self.sale_order.id,
        ))
        self.assertIn(self.sale_order.name, layout_form.preview, "The preview should render the quotation")
        self.assertNotIn('o_shape_bubble_1', layout_form.preview)

        layout_form.report_layout_id = self.env.ref('web.report_layout_bubble')
        self.assertIn('o_shape_bubble_1', layout_form.preview)

        layout_form.report_tables_id = 'bold'
        self.assertIn('o_table_bold', layout_form.preview)
