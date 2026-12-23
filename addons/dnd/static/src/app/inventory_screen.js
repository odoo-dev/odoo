import { Component, t, useProps } from "@odoo/owl";
import { selectionLabel } from "@dnd/app/utils";

export class InventoryScreen extends Component {
    static template = "dnd.InventoryScreen";
    props = useProps({
        player: t.object().optional(),
        items: t.array(),
        selections: t.object(),
        isGameMaster: t.boolean(),
        onAddItem: t.function(),
        onRemoveItem: t.function(),
    });

    selectionLabel(field, value) {
        return selectionLabel(this.props.selections[field], value);
    }
}
