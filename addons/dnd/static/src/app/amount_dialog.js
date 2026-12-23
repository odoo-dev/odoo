import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

/**
 * Picks an amount with one spinner per digit, then applies it as a gain
 * (positive button) or a loss (negative button).
 */
export class AmountDialog extends Component {
    static template = "dnd.AmountDialog";
    static components = { Dialog };
    props = useProps({
        title: t.string(),
        label: t.string(),
        value: t.string(),
        positiveLabel: t.string(),
        negativeLabel: t.string(),
        // Receives the signed amount.
        onApply: t.function(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({ digits: [0, 0, 0], applying: false });
    }

    get amount() {
        return this.state.digits.reduce((total, digit) => total * 10 + digit, 0);
    }

    increment(index) {
        this.state.digits[index] = (this.state.digits[index] + 1) % 10;
    }

    decrement(index) {
        this.state.digits[index] = (this.state.digits[index] + 9) % 10;
    }

    async apply(sign) {
        if (!this.amount || this.state.applying) {
            return;
        }
        this.state.applying = true;
        try {
            await this.props.onApply(sign * this.amount);
            this.props.close();
        } finally {
            this.state.applying = false;
        }
    }
}
