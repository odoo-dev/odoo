import { registry } from "@web/core/registry";
import { listTextField, ListTextField } from "@web/views/fields/text/text_field";

export class StockMoveDescriptionPicking extends ListTextField {
    get value() {
        const value = super.value;
        const record = this.props.record.data;
        const productName = record.product_id.display_name;
        // The default description is the product name in the document language
        // (e.g. the customer's language), which can differ from the user's one.
        const productNameInMoveLang = record.product_display_name_lang;
        if (value === productName || (productNameInMoveLang && value === productNameInMoveLang)) {
            return "";
        }
        return value.trim();
    }
}

export const stockMoveDescriptionPickingField = {
    ...listTextField,
    component: StockMoveDescriptionPicking,
};

registry.category("fields").add("list.description_picking_text", stockMoveDescriptionPickingField);
