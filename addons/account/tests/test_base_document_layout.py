from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestAccountBaseDocumentLayout(AccountTestInvoicingCommon):

    def test_invoice_preview_follows_wizard_layout(self):
        company = self.company_data['company']
        company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        company.report_tables_id = 'light'
        invoice = self.init_invoice('out_invoice', products=self.product_a)

        layout_form = Form(self.env['base.document.layout'].with_context(
            active_model='account.move',
            active_id=invoice.id,
        ))
        self.assertIn('invoice_main', layout_form.preview, "The preview should render the invoice")
        self.assertNotIn('o_shape_bubble_1', layout_form.preview)

        layout_form.report_layout_id = self.env.ref('web.report_layout_bubble')
        self.assertIn('o_shape_bubble_1', layout_form.preview)

        layout_form.report_tables_id = 'bold'
        self.assertIn('o_table_bold', layout_form.preview)
