import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useProps, t } from "@odoo/owl";

/**
 * [PROP] A select of font weights. By default, it sets theme variables
 * (ThemeFontWeightOption); the Custom button's Font Weight row gives it an
 * inline style action.
 */
export class FontWeightPicker extends BaseOptionComponent {
    static template = "website.FontWeightPicker";
    props = useProps({
        variables: t.array().optional(),
        weights: t.array(),
        disabled: t.boolean().optional(false),
        // [PROP] Another action than the theme variables' one (the Custom
        // button writes an inline style), and its actionParam.
        action: t.string().optional("customizeWebsiteFontWeight"),
        actionParam: t.any().optional(),
        // [PROP] The Custom button shows its current weight: no "Auto".
        hasAuto: t.boolean().optional(true),
    });

    get actionParam() {
        return this.props.actionParam ?? { mainParam: this.props.variables };
    }
}
