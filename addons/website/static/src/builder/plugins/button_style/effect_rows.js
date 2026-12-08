import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { EFFECTS } from "./utils";

/**
 * [PROP] Base of the Hover Effect and On Click Effect rows: the effect list
 * and the labels. The subclasses choose what a select writes.
 */
export class EffectRows extends BaseOptionComponent {
    setup() {
        super.setup();
        this.effects = EFFECTS;
        this.kinds = Object.keys(EFFECTS);
    }

    /**
     * @param {Object} effect an entry of EFFECTS
     * @param {Object} item an item of `effect.items`
     * @returns {Object} the props of the item's BuilderSelectItem
     */
    itemProps(effect, item) {
        throw new Error("to be implemented by the subclass");
    }
}
