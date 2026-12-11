import { Component, markup, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useSelfOrder } from "@pos_self_order/app/services/self_order_service";

export class FreeDeliveryHint extends Component {
    static template = "pos_self_order.FreeDeliveryHint";
    props = useProps({ showProgress: t.boolean().optional() });

    setup() {
        this.selfOrder = useSelfOrder();
    }

    getMinAmount() {
        return this.selfOrder.currentOrder.preset_id.free_delivery_min_amount;
    }

    getMessage(missingAmount) {
        const minAmount = this.getMinAmount();
        if (missingAmount >= minAmount) {
            return _t("Free delivery from %(amount)s", { amount: this.formatAmount(minAmount) });
        }
        return _t("Add %(amount)s to get free delivery", {
            amount: this.formatAmount(missingAmount),
        });
    }

    formatAmount(amount) {
        return markup`<b class="text-body">${this.selfOrder.formatMonetary(amount)}</b>`;
    }

    getProgress(missingAmount) {
        return Math.round(100 * (1 - missingAmount / this.getMinAmount()));
    }
}
