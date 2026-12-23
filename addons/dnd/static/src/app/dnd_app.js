import { Component, onWillStart, proxy, t, usePlugin, useProps } from "@odoo/owl";
import { DialogPlugin } from "@web/core/dialog/dialog_plugin";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { ORM } from "@web/core/orm_plugin";
import { AmountDialog } from "@dnd/app/amount_dialog";
import { InventoryScreen } from "@dnd/app/inventory_screen";
import { ItemDialog } from "@dnd/app/item_dialog";
import { PlayerCreateDialog } from "@dnd/app/player_create_dialog";
import { PlayerScreen } from "@dnd/app/player_screen";
import { SquadScreen } from "@dnd/app/squad_screen";

const PLAYER_FIELDS = [
    "name",
    "race",
    "character_class",
    "armor_class",
    "coins",
    "hp",
    "max_hp",
    "is_mine",
];
const ITEM_FIELDS = ["name", "category", "rarity", "player_id"];

export class DndApp extends Component {
    static template = "dnd.DndApp";
    static components = { InventoryScreen, PlayerScreen, SquadScreen, MainComponentsContainer };
    props = useProps({
        isGameMaster: t.boolean(),
        // 0 when the current user plays no character.
        ownPlayerId: t.number(),
    });

    setup() {
        this.orm = usePlugin(ORM);
        this.dialog = usePlugin(DialogPlugin);
        this.state = proxy({
            screen: this.props.ownPlayerId ? "player" : "squad",
            selectedPlayerId: this.props.ownPlayerId || false,
            players: [],
            items: [],
            users: [],
            selections: {},
        });
        onWillStart(() => Promise.all([this.loadSelections(), this.reload()]));
    }

    get selectedPlayer() {
        return this.state.players.find((p) => p.id === this.state.selectedPlayerId) || null;
    }

    get selectedPlayerItems() {
        return this.state.items.filter((item) => item.player_id?.[0] === this.state.selectedPlayerId);
    }

    canEdit(player) {
        return Boolean(player) && (this.props.isGameMaster || player.is_mine);
    }

    // -------------------------------------------------------------------------
    // Data
    // -------------------------------------------------------------------------

    async loadSelections() {
        const [playerFields, itemFields] = await Promise.all([
            this.orm.call("dnd.player", "fields_get", [["race", "character_class"]], {
                attributes: ["selection"],
            }),
            this.orm.call("dnd.item", "fields_get", [["category", "rarity"]], {
                attributes: ["selection"],
            }),
        ]);
        this.state.selections = {
            race: playerFields.race.selection,
            character_class: playerFields.character_class.selection,
            category: itemFields.category.selection,
            rarity: itemFields.rarity.selection,
        };
    }

    async reload() {
        const playerFields = this.props.isGameMaster ? [...PLAYER_FIELDS, "user_id"] : PLAYER_FIELDS;
        const [players, items, users] = await Promise.all([
            this.orm.searchRead("dnd.player", [], playerFields),
            this.orm.searchRead("dnd.item", [], ITEM_FIELDS),
            this.props.isGameMaster
                ? this.orm.searchRead("res.users", [["share", "=", false]], ["name"])
                : Promise.resolve([]),
        ]);
        Object.assign(this.state, { players, items, users });
        if (!this.selectedPlayer) {
            this.state.selectedPlayerId = this.props.ownPlayerId || players[0]?.id || false;
        }
    }

    // -------------------------------------------------------------------------
    // Navigation
    // -------------------------------------------------------------------------

    async goTo(screen) {
        // For a player, the bottom bar always leads back to his own character:
        // other characters are only visited from the squad.
        if (screen !== "squad" && !this.props.isGameMaster && this.props.ownPlayerId) {
            this.state.selectedPlayerId = this.props.ownPlayerId;
        }
        this.state.screen = screen;
        await this.reload();
    }

    openPlayer(playerId) {
        this.state.selectedPlayerId = playerId;
        this.state.screen = "player";
    }

    // -------------------------------------------------------------------------
    // Player actions
    // -------------------------------------------------------------------------

    async callPlayer(player, method, args = []) {
        await this.orm.call("dnd.player", method, [[player.id], ...args]);
        await this.reload();
    }

    fullHeal(player) {
        return this.callPlayer(player, "action_full_heal");
    }

    editCoins(player) {
        this.dialog.add(AmountDialog, {
            title: _t("Coins"),
            label: _t("Coins"),
            value: String(player.coins),
            positiveLabel: _t("Gain"),
            negativeLabel: _t("Spend / Lose"),
            onApply: (amount) => this.callPlayer(player, "action_change_coins", [amount]),
        });
    }

    editHp(player) {
        this.dialog.add(AmountDialog, {
            title: _t("Hit Points"),
            label: _t("HP"),
            value: `${player.hp} / ${player.max_hp}`,
            positiveLabel: _t("Heal"),
            negativeLabel: _t("Take Hit"),
            onApply: (amount) => this.callPlayer(player, "action_change_hp", [amount]),
        });
    }

    async setPlayerUser(player, userId) {
        await this.orm.write("dnd.player", [player.id], { user_id: userId || false });
        await this.reload();
    }

    createPlayer() {
        this.dialog.add(PlayerCreateDialog, {
            selections: this.state.selections,
            users: this.state.users,
            onSave: async (values) => {
                const [playerId] = await this.orm.create("dnd.player", [values]);
                await this.reload();
                this.openPlayer(playerId);
            },
        });
    }

    // -------------------------------------------------------------------------
    // Item actions (game master only)
    // -------------------------------------------------------------------------

    addItem(player) {
        this.dialog.add(ItemDialog, {
            playerName: player.name,
            selections: this.state.selections,
            onSave: async (values) => {
                await this.orm.create("dnd.item", [{ ...values, player_id: player.id }]);
                await this.reload();
            },
        });
    }

    removeItem(item) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove item"),
            body: _t("Remove “%(item)s” from %(player)s's inventory?", {
                item: item.name,
                player: item.player_id[1],
            }),
            confirmLabel: _t("Remove"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.unlink("dnd.item", [item.id]);
                await this.reload();
            },
            cancel: () => {},
            cancelLabel: _t("Cancel"),
        });
    }
}
