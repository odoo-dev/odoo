import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { BuilderSlidingPanel } from "@html_builder/core/building_blocks/builder_sliding_panel";
import { BorderConfigurator } from "@html_builder/plugins/border_configurator_option";
import { ButtonSelectRow } from "@html_builder/plugins/button_style/button_select_row";
import { ButtonShapeSelect } from "@html_builder/plugins/button_style/button_shape_select";
import { ButtonSizedRow } from "@html_builder/plugins/button_style/button_sized_row";
import { RevertOnClearNumberInput } from "@html_builder/plugins/button_style/revert_on_clear_number_input";
import { TEXT_STYLE_ITEMS } from "@html_builder/plugins/button_style/utils";
import { HighlightThemeRowPlugin } from "@html_builder/sidebar/highlight_theme_row_plugin";
import { BUTTON_SIZES } from "@html_editor/utils/button_style";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { t, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ThemeFontFamilyOption } from "../theme/theme_fontfamily_option";
import { ThemeFontWeightOption } from "../theme/theme_font_weight_option";
import { EffectRows } from "./effect_rows";
import { BUTTON_PANEL_INPUTS, getThemeButtonRowId, THEME_BUTTON_TYPES } from "./utils";

const btnTypeProp = t.selection(THEME_BUTTON_TYPES.map(({ id }) => id));

/**
 * [PROP] A ButtonSizedRow of a button type's panel on Theme > Button: it sets
 * the type's theme variables (`btn-primary-font-size`, `-lg` for a size), in
 * rem, with a sub-row per size. It shows the shared value when the type has
 * none (website.scss's `:root` print).
 */
export class ThemeButtonSizedRow extends ButtonSizedRow {
    static propShape = {
        ...ButtonSizedRow.propShape,
        btnType: btnTypeProp,
        saveUnit: t.string().optional("rem"),
    };
    sizes = BUTTON_SIZES.filter(({ size }) => size);

    param(prop, size) {
        return `btn-${this.props.btnType}-${super.param(prop, size)}`;
    }
}

/**
 * [PROP] A ButtonSelectRow of a button type's panel on Theme > Button: it sets
 * the type's theme variable (`btn-primary-text-transform`).
 */
export class ThemeButtonSelectRow extends ButtonSelectRow {
    static propShape = { ...ButtonSelectRow.propShape, btnType: btnTypeProp };

    param(prop) {
        return `btn-${this.props.btnType}-${super.param(prop)}`;
    }
}

/** [PROP] Font Family row of a button type on Theme > Button: the theme's fonts. */
export class ThemeButtonFontFamilyRow extends BaseOptionComponent {
    static template = "website.ThemeButtonFontFamilyRow";
    static components = { ThemeFontFamilyOption };
    props = useProps({ btnType: btnTypeProp });
}

/** [PROP] Font Weight row of a button type on Theme > Button: the theme font's weights. */
export class ThemeButtonFontWeightRow extends BaseOptionComponent {
    static template = "website.ThemeButtonFontWeightRow";
    static components = { ThemeFontWeightOption };
    props = useProps({ btnType: btnTypeProp });
}

/**
 * [PROP] Theme > Button's Border row: BorderConfigurator on the type's
 * variables (`btn-primary-border-width`); emptied, the width keeps the theme
 * value. The color comes from the theme's palette, shown as a read-only swatch.
 */
export class ThemeButtonBorderConfigurator extends BorderConfigurator {
    static template = "website.ThemeButtonBorderConfigurator";
    static components = { RevertOnClearNumberInput };
    static propShape = {
        ...BorderConfigurator.propShape,
        withRoundCorner: t.boolean().optional(false),
        withBSClass: t.boolean().optional(false),
        action: t.string().optional("customizeWebsiteVariable"),
        btnType: btnTypeProp,
    };

    setup() {
        super.setup();
        this.borderColorTooltip = _t("Defined in Theme > Website > Colors");
        this.borderColor = useDomState(() => ({
            value: getCSSVariableValue(
                `o-cc1-btn-${this.props.btnType}-border`,
                getHtmlStyle(this.env.editor.document)
            ),
        }));
    }

    getStyleActionParam(param) {
        return `btn-${this.props.btnType}-border-${param}`;
    }
}

/**
 * [PROP] The panel of a button type (`btnType`) on Theme > Button: its rows
 * set the type's theme variables. ThemeButtonOption opens it from the type's
 * brush.
 */
export class ThemeButtonPanel extends BaseOptionComponent {
    static template = "website.ThemeButtonPanel";
    static components = {
        ButtonShapeSelect,
        ThemeButtonBorderConfigurator,
        ThemeButtonFontFamilyRow,
        ThemeButtonFontWeightRow,
        ThemeButtonSelectRow,
        ThemeButtonSizedRow,
    };
    props = useProps({ btnType: btnTypeProp });
    inputs = BUTTON_PANEL_INPUTS;
    textStyleItems = TEXT_STYLE_ITEMS;
}

/**
 * [PROP] The Hover Effect and On Click Effect rows of the theme's buttons or
 * links (`target`).
 */
export class ThemeEffectRows extends EffectRows {
    static template = "website.ThemeEffectRows";
    props = useProps({
        target: t.selection(["btn", "link"]).optional("btn"),
    });

    itemProps(effect, item) {
        return { actionValue: item.value };
    }
}

/**
 * [PROP] Theme > Button: per type, its Style and the brush of its panel
 * (ThemeButtonPanel), then the effect rows. The Style selects use the
 * `customizeButtonStyle` action (customize_website_plugin.js).
 */
export class ThemeButtonOption extends BaseOptionComponent {
    static template = "website.ThemeButtonOption";
    static components = {
        BuilderSlidingPanel,
        ButtonShapeSelect,
        ThemeButtonPanel,
        ThemeEffectRows,
    };

    setup() {
        super.setup();
        this.btnTypes = THEME_BUTTON_TYPES;
        // The type whose panel opens with the tab: its row is the target
        // (the edit icon of a button's Type select).
        this.openPanelRowId = usePlugin(HighlightThemeRowPlugin).targetRowId();
    }

    getRowId(btnType) {
        return getThemeButtonRowId(btnType);
    }
}
