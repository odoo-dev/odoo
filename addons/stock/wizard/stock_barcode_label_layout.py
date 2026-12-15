from odoo import api, models


class StockBarcodeLabelLayout(models.AbstractModel):
    _name = 'stock.barcode.label.layout'
    _description = 'Prepare Name and Barcode Labels'

    @api.model
    def _prepare_report_data(self, records, print_format):
        """Prepare the data of the product label reports to print a name and barcode label for
        each record of a model having a ``barcode`` field (e.g. locations, operation types).
        """
        is_zpl = print_format == 'zpl'
        return {
            'labels': [{
                'barcode_value': record.barcode or '',
                'barcode_text': record.barcode or '',
                'name': record.display_name,
            } for record in records],
            'label_template': 'stock.barcode_zpl_label' if is_zpl else 'stock.barcode_4x7_label',
            'layout': {
                'rows': 1 if is_zpl else 7,
                'columns': 1 if is_zpl else 4,
            },
        }

    @api.model
    def _process_labels(self, records, print_format):
        report_xml_id = 'product.report_product_template_label_zpl' if print_format == 'zpl' else 'product.action_report_product_label_pdf'
        data = self._prepare_report_data(records, print_format)
        action = self.env.ref(report_xml_id).report_action(None, data=data, config=False)
        action['close_on_report_download'] = True
        return action
