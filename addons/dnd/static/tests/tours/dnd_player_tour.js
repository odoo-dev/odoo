import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("dnd_player_tour", {
    steps: () => [
        {
            content: "The app opens on the player's own character",
            trigger: ".o_dnd_player_name:contains(Aria)",
        },
        {
            content: "Race, class and armor class are shown",
            trigger: ".o_dnd_player_race_class:contains(Elf - Ranger) + .o_dnd_stat .o_dnd_player_ac:contains(14)",
        },
        {
            content: "Open the coins dialog",
            trigger: ".o_dnd_edit_coins",
            run: "click",
        },
        {
            content: "Set the hundreds digit to 1 (amount 100)",
            trigger: ".o_dnd_amount_dialog .o_dnd_spinner_0 .o_dnd_spinner_up",
            run: "click",
        },
        {
            content: "Spend more coins than the player owns",
            trigger: ".o_dnd_amount_dialog:has(.o_dnd_spinner_0 .o_dnd_spinner_value:contains(1)) .o_dnd_amount_negative",
            run: "click",
        },
        {
            content: "The purse is emptied, not negative",
            trigger: "body:not(:has(.o_dnd_amount_dialog)) .o_dnd_player_coins:contains(0)",
        },
        {
            content: "Fully heal",
            trigger: ".o_dnd_full_heal",
            run: "click",
        },
        {
            content: "HP are back to the max",
            trigger: ".o_dnd_player_hp:contains(30 / 30)",
        },
        {
            content: "The linked user is not shown to players",
            trigger: ".o_dnd_player:not(:has(.o_dnd_player_user))",
        },
        {
            content: "Open the inventory",
            trigger: ".o_dnd_nav_inventory",
            run: "click",
        },
        {
            content: "The legendary item is shown, without the game master's buttons",
            trigger: ".o_dnd_inventory:not(:has(.o_dnd_add_item)) .o_dnd_rarity_legendary .o_dnd_item_category:contains(Sword)",
        },
        {
            content: "Open the squad",
            trigger: ".o_dnd_nav_squad",
            run: "click",
        },
        {
            content: "Open another player",
            trigger: ".o_dnd_squad_card:contains(Borin)",
            run: "click",
        },
        {
            content: "Another player's character cannot be edited",
            trigger: ".o_dnd_player:has(.o_dnd_player_name:contains(Borin)):not(:has(.o_dnd_edit_coins)):not(:has(.o_dnd_full_heal))",
        },
    ],
});
