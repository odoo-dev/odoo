import { Component, useProps, signal, t } from "@odoo/owl";
import { useTimedPress } from "@point_of_sale/app/utils/use_timed_press";
import { formatCurrency } from "@web/core/currency";

/**
 * Header of a group of combo sets (combo parent lines of the same product displayed as
 * one line). Each set is then displayed with `ComboSetOrderline`.
 */
export class ComboGroupOrderline extends Component {
    static template = "point_of_sale.ComboGroupOrderline";
    props = useProps({
        group: t.array(),
        onClick: t.function().optional(() => () => {}),
        onLongPress: t.function().optional(() => () => {}),
    });

    root = signal.ref();

    setup() {
        useTimedPress(this.root, [
            {
                type: "release",
                maxDelay: 500,
                callback: (event, duration) => this.props.onClick(event, duration),
            },
            {
                type: "hold",
                delay: 500,
                callback: (event, duration) => this.props.onLongPress(event, duration),
            },
        ]);
    }

    get isSelected() {
        const first = this.props.group[0];
        return Boolean(first.order_id.getSelectedComboGroup()?.includes(first));
    }

    get values() {
        const lines = this.props.group;
        const first = lines[0];
        const qty = lines.reduce((total, line) => total + line.getQuantity(), 0);
        const price = lines.reduce((total, line) => total + line.displayPrice, 0);
        const discount = first.getDiscountStr();
        return {
            qty: Number.isInteger(qty) ? qty : qty.toFixed(2),
            name: first.orderDisplayProductName.name,
            price: formatCurrency(price, first.currency.id),
            discount: discount && discount !== "0" && discount,
        };
    }
}
