import { Component, useProps, t } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { ResPartner } from "@point_of_sale/app/models/res_partner";

export class PartnerLine extends Component {
    static template = "point_of_sale.PartnerLine";
    static components = { Dropdown, DropdownItem };
    props = useProps({
        close: t.function(),
        partner: t.instanceOf(ResPartner),
        isSelected: t.boolean(),
        isBalanceDisplayed: t.boolean(),
        highlight: t.string().optional(),
        onClickEdit: t.function(),
        onClickUnselect: t.function(),
        onClickPartner: t.function(),
        onClickOrders: t.function(),
    });

    setup() {
        this.pos = usePos();
        this.ui = this.pos.ui;
        // A Dropdown is expensive to set up: only mount it once the menu is opened.
        this.dropdown = useDropdownState();
    }

    onKeydown(ev) {
        if (ev.target !== ev.currentTarget || !["Enter", " "].includes(ev.key)) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        this.props.onClickPartner(this.props.partner);
    }

    splitMatch(text) {
        const query = this.props.highlight?.trim().toLowerCase();
        const index = query ? text.toLowerCase().indexOf(query) : -1;
        if (index < 0) {
            return [{ text, match: false }];
        }
        const end = index + query.length;
        return [
            { text: text.slice(0, index), match: false },
            { text: text.slice(index, end), match: true },
            { text: text.slice(end), match: false },
        ];
    }

    getInitials() {
        const words = (this.props.partner.name || "").trim().split(/\s+/);
        return ((words[0]?.[0] || "") + (words[1]?.[0] || "")).toUpperCase();
    }

    getAvatarColor() {
        return (this.props.partner.id % 11) + 1;
    }
}
