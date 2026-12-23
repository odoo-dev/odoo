import { Component, t, useProps } from "@odoo/owl";
import { hpColorClass, hpPercent, selectionLabel } from "@dnd/app/utils";

export class SquadScreen extends Component {
    static template = "dnd.SquadScreen";
    props = useProps({
        players: t.array(),
        selections: t.object(),
        selectedPlayerId: t.number(),
        isGameMaster: t.boolean(),
        onOpenPlayer: t.function(),
        onCreatePlayer: t.function(),
    });

    raceAndClass(player) {
        return [
            selectionLabel(this.props.selections.race, player.race),
            selectionLabel(this.props.selections.character_class, player.character_class),
        ].join(" - ");
    }

    hpPercent(player) {
        return hpPercent(player);
    }

    hpColorClass(player) {
        return hpColorClass(player);
    }
}
