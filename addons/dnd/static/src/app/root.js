import { whenReady } from "@odoo/owl";
import { mountComponent } from "@web/env";
import { DndApp } from "@dnd/app/dnd_app";

whenReady(() =>
    mountComponent(DndApp, document.body, {
        name: "Dungeons & Dragons",
        props: {
            isGameMaster: Boolean(odoo.dnd_info?.is_game_master),
            ownPlayerId: odoo.dnd_info?.own_player_id || 0,
        },
    })
);
