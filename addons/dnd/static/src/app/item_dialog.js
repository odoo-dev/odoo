import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class ItemDialog extends Component {
    static template = "dnd.ItemDialog";
    static components = { Dialog };
    props = useProps({
        playerName: t.string(),
        selections: t.object(),
        onSave: t.function(),
        close: t.function(),
    });

    setup() {
        this.name = signal("");
        this.category = signal("other");
        this.rarity = signal("common");
        this.state = proxy({ saving: false });
    }

    get title() {
        return _t("Give an item to %s", this.props.playerName);
    }

    get canSave() {
        return Boolean(this.name().trim()) && !this.state.saving;
    }

    async save() {
        if (!this.canSave) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onSave({
                name: this.name().trim(),
                category: this.category(),
                rarity: this.rarity(),
            });
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}
