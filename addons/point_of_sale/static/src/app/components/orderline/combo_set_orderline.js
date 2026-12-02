import { _t } from "@web/core/l10n/translation";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";

/**
 * Row of a combo set (combo parent line) inside a group of combo sets displayed as one line,
 * see `ComboGroupOrderline` for the header of the group.
 */
export class ComboSetOrderline extends Orderline {
    get group() {
        return this.line.order_id.getComboGroupLines(this.line);
    }

    get isGroupSelected() {
        return Boolean(this.line.order_id.getSelectedComboGroup());
    }

    get lineContainerClasses() {
        return {
            ...super.lineContainerClasses,
            // When the whole group is selected, only its header is highlighted
            selected: super.lineContainerClasses.selected && !this.isGroupSelected,
            "orderline-combo-set border-start fst-italic ms-4": true,
        };
    }

    get lineScreenValues() {
        const values = super.lineScreenValues;
        if (!Object.keys(values).length) {
            return values;
        }
        values.name = _t("Combo %s", this.group.indexOf(this.line) + 1);
        // The discount is the same for all the sets and is displayed on the header
        values.discount = false;
        return values;
    }
}
