import { registry } from "@web/core/registry";
import { Base } from "./related_models";

export class ProductTemplateAttributeValue extends Base {
    static pythonModel = "product.template.attribute.value";
    static enableLazyGetters = false;

    getExtraPrice(quantity = 1) {
        if (quantity <= 0) {
            return 0;
        }
        if (this.price_extra) {
            return this.price_extra * quantity;
        }
        return Math.max(0, quantity - (this.free_qty || 0)) * (this.extra_price_after_free || 0);
    }
}

registry
    .category("pos_available_models")
    .add(ProductTemplateAttributeValue.pythonModel, ProductTemplateAttributeValue);
