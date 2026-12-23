import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

function toPositiveInt(value) {
    return Math.max(parseInt(value) || 0, 0);
}

export class PlayerCreateDialog extends Component {
    static template = "dnd.PlayerCreateDialog";
    static components = { Dialog };
    props = useProps({
        selections: t.object(),
        users: t.array(),
        onSave: t.function(),
        close: t.function(),
    });

    setup() {
        this.title = _t("New player");
        this.name = signal("");
        this.race = signal("human");
        this.characterClass = signal("fighter");
        this.armorClass = signal("10");
        this.maxHp = signal("10");
        this.coins = signal("0");
        this.userId = signal("");
        this.state = proxy({ saving: false });
    }

    get canSave() {
        return (
            Boolean(this.name().trim()) && toPositiveInt(this.maxHp()) > 0 && !this.state.saving
        );
    }

    async save() {
        if (!this.canSave) {
            return;
        }
        this.state.saving = true;
        const maxHp = toPositiveInt(this.maxHp());
        try {
            await this.props.onSave({
                name: this.name().trim(),
                race: this.race(),
                character_class: this.characterClass(),
                armor_class: toPositiveInt(this.armorClass()),
                max_hp: maxHp,
                hp: maxHp,
                coins: toPositiveInt(this.coins()),
                user_id: parseInt(this.userId()) || false,
            });
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}
