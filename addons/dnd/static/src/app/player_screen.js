import { Component, t, useProps } from "@odoo/owl";
import { hpColorClass, hpPercent, selectionLabel } from "@dnd/app/utils";

export class PlayerScreen extends Component {
    static template = "dnd.PlayerScreen";
    props = useProps({
        player: t.object().optional(),
        selections: t.object(),
        isGameMaster: t.boolean(),
        canEdit: t.boolean(),
        users: t.array(),
        onFullHeal: t.function(),
        onEditCoins: t.function(),
        onEditHp: t.function(),
        onSetUser: t.function(),
    });

    get raceAndClass() {
        const { race, character_class } = this.props.player;
        return [
            selectionLabel(this.props.selections.race, race),
            selectionLabel(this.props.selections.character_class, character_class),
        ].join(" - ");
    }

    get hpPercent() {
        return hpPercent(this.props.player);
    }

    get hpColorClass() {
        return hpColorClass(this.props.player);
    }

    onUserChange(ev) {
        this.props.onSetUser(this.props.player, parseInt(ev.target.value) || false);
    }
}
