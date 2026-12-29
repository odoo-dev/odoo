import { models } from "@web/../tests/web_test_helpers";
import { serializeDateTime } from "@web/core/l10n/dates";

const { DateTime } = luxon;

export class ProductReplenish extends models.ServerModel {
    _name = "product.replenish";

    /**
     * Server's defaults for the required fields of the form: the
     * template's variant, one unit, now.
     */
    default_get(fields) {
        const result = super.default_get(...arguments);
        if (result.product_tmpl_id && !result.product_id) {
            [result.product_id] = this.env["product.product"].search([
                ["product_tmpl_id", "=", result.product_tmpl_id],
            ]);
        }
        result.quantity = 1;
        result.date_planned = serializeDateTime(DateTime.now());
        return result;
    }
}
