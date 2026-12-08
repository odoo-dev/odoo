import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { t, useProps } from "@odoo/owl";

/** [PROP] A select row on the style `param(prop)`, which subclasses may change. */
export class ButtonSelectRow extends BaseOptionComponent {
    static template = "html_builder.ButtonSelectRow";
    static propShape = {
        label: t.string(),
        prop: t.string(),
        items: t.array(t.object({ value: t.or([t.string(), t.number()]), label: t.string() })),
        // None: the BuilderContext's.
        action: t.string().optional(),
    };
    props = useProps(this.constructor.propShape);

    param(prop) {
        return prop;
    }
}
