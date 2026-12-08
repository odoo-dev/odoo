import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { t, useProps } from "@odoo/owl";
import { RevertOnClearNumberInput } from "./revert_on_clear_number_input";

/**
 * [PROP] A row of number inputs, one per `inputs` entry, repeated in a
 * collapsed sub-row per size of `sizes`: none here, subclasses give the button
 * sizes. The action param of an input is `param(prop, size)`, which
 * subclasses may change. Its inputs show px and save in `saveUnit`.
 */
export class ButtonSizedRow extends BaseOptionComponent {
    static template = "html_builder.ButtonSizedRow";
    static components = { RevertOnClearNumberInput };
    static propShape = {
        label: t.string(),
        inputs: t.array(t.object({ prop: t.string() })),
        // None: the BuilderContext's.
        action: t.string().optional(),
        saveUnit: t.string().optional(),
    };
    props = useProps(this.constructor.propShape);
    // BUTTON_SIZES' shape.
    sizes = [];

    param(prop, size) {
        return `${prop}${size ? `-${size}` : ""}`;
    }
}
