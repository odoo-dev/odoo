import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { BuilderSlidingPanel } from "@html_builder/core/building_blocks/builder_sliding_panel";
import {
    ButtonStyleNumberInput,
    ButtonStyleRows,
} from "@html_builder/plugins/button_style/button_style_rows";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ButtonEffectRows } from "../button_effect_rows";
import { THEME_BUTTON_TYPES } from "../customize_website_plugin";
import { ThemeFontFamilyOption } from "./theme_fontfamily_option";
import { ThemeFontWeightOption } from "./theme_font_weight_option";

/**
 * [PROP] The rows of a button type's panel on Theme > Button (`btnType`),
 * with the "theme" scope of the `button_style_rows` resources.
 */
export class ThemeButtonStyleRows extends ButtonStyleRows {
    static propShape = {
        ...ButtonStyleRows.propShape,
        btnType: t.selection(THEME_BUTTON_TYPES.map(({ id }) => id)),
    };
}

/**
 * [PROP] A row of Theme > Button's panel replacing html_builder's (`row.id`):
 * the theme's font and weights, the border color of the theme's palette.
 */
export class ThemeButtonStyleRow extends BaseOptionComponent {
    static template = "website.ThemeButtonStyleRow";
    static components = { ButtonStyleNumberInput, ThemeFontFamilyOption, ThemeFontWeightOption };
    props = useProps({ rows: t.object(), row: t.object() });

    setup() {
        super.setup();
        if (this.props.row.id === "border") {
            this.borderColorTooltip = _t("Defined in Theme > Website > Colors");
            this.borderColor = useDomState(() => ({
                value: getCSSVariableValue(
                    `o-cc1-btn-${this.props.rows.props.btnType}-border`,
                    getHtmlStyle(this.env.editor.document)
                ),
            }));
        }
    }
}

export class ThemeButtonOption extends BaseOptionComponent {
    static template = "website.ThemeButtonOption";
    static components = {
        BuilderSlidingPanel,
        ButtonEffectRows,
        ThemeButtonStyleRows,
    };

    setup() {
        super.setup();
        this.btnTypes = THEME_BUTTON_TYPES;
        // [PROP] Only the theme has a value per size: a Custom button has
        // one size.
        this.sizes = [
            { id: "sm", label: _t("Small") },
            { id: "lg", label: _t("Large") },
        ];
    }
}
