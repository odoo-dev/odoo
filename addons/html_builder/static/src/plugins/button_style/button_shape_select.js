import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BUTTON_SHAPES } from "@html_editor/utils/button_style";
import { t, useProps } from "@odoo/owl";
import { ResetToDefaultSelect } from "./reset_to_default_select";

/**
 * [PROP] The Style select of a button (Fill, Outline...). With `withReset`, a
 * × goes back to `defaultShape`, shown when the button has its own Style
 * (the action's `getOwnShape`).
 */
export class ButtonShapeSelect extends BaseOptionComponent {
    static template = "html_builder.ButtonShapeSelect";
    static dependencies = ["builderActions"];
    static components = { ResetToDefaultSelect };
    props = useProps({
        action: t.string().optional("buttonShapeAction"),
        actionParam: t.string().optional(),
        withReset: t.boolean().optional(false),
        defaultShape: t.or([t.string(), t.function()]).optional(),
    });
    buttonShapesData = BUTTON_SHAPES;

    setup() {
        super.setup();
        this.getDefaultShape = (el) => {
            const { defaultShape } = this.props;
            return typeof defaultShape === "function" ? defaultShape(el) : defaultShape;
        };
        this.getOwnShape = (el) =>
            this.dependencies.builderActions.getAction(this.props.action).getOwnShape(el);
        this.getShapeResetProps = ({ defaultValue }) => ({
            action: this.props.action,
            actionValue: defaultValue,
        });
    }
}
