import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BuilderFontFamilyPicker } from "@html_builder/core/building_blocks/builder_fontfamilypicker";
import { useDomState } from "@html_builder/core/utils";
import { ButtonStyleOption } from "@html_builder/plugins/button_style/button_style_option";
import { CustomButtonPanel } from "@html_builder/plugins/button_style/custom_button_panel";
import { CustomButtonLook } from "@html_builder/plugins/button_style/custom_button_look";
import { ButtonAxisStyleAction } from "@html_builder/plugins/button_style/custom_style_actions";
import { convertLength, DEFAULT_FONT_WEIGHTS } from "@html_builder/plugins/button_style/utils";
import { ResetToDefaultSelect } from "@html_builder/plugins/button_style/reset_to_default_select";
import { parseRfs, rfs } from "@html_builder/utils/utils_css";
import { Plugin } from "@html_editor/plugin";
import { registry } from "@web/core/registry";
import { FontWeightPicker } from "../font/font_weight_picker";
import {
    BUTTON_PANEL_INPUTS,
    EFFECTS,
    getDefaultShape,
    getThemeButtonRowId,
    getThemeButtonValue,
    getThemeFontSize,
} from "./utils";
import { EffectRows } from "./effect_rows";

/**
 * [PROP] Sets a Custom button's `--btn-margin-x|y` variables (website.scss
 * applies them between buttons only). Unset, `.btn` gives 0.
 */
export class WebsiteButtonMarginAction extends ButtonAxisStyleAction {
    static id = "websiteButtonMargin";
    static SIDES = {
        "margin-y": ["--btn-margin-y"],
        "margin-x": ["--btn-margin-x"],
    };
}
export const MARGIN_STYLES = Object.values(WebsiteButtonMarginAction.SIDES).flat();

const unquote = (value) => value.replace(/^['"]|['"]$/g, "");

/**
 * [PROP] Font family picker of a Custom button: the page loads only the fonts
 * a theme font key uses (font_urls_export.scss), so it lists only those (the
 * page's @font-face rules) and the system fonts, without "Add a Custom Font".
 */
class WebsiteButtonFontFamilyPicker extends BuilderFontFamilyPicker {
    static template = "website.WebsiteButtonFontFamilyPicker";

    get loadedFonts() {
        const loaded = new Set(
            [...this.env.editor.document.fonts].map((fontFace) => unquote(fontFace.family))
        );
        return this.fonts.filter(
            (font) => font.type === "system" || loaded.has(unquote(font.fontFamilyValue))
        );
    }
}

/** [PROP] Font Family row of a Custom button. */
export class WebsiteButtonFontFamilyRow extends BaseOptionComponent {
    static template = "website.WebsiteButtonFontFamilyRow";
    static components = { WebsiteButtonFontFamilyPicker };
}

/**
 * [PROP] Font Weight row of a Custom button: the weights of the button's font,
 * from themeTab.getFontWeights (the page's @font-face rules). A system font
 * (Arial...) has none, so it gets Normal / Bold.
 */
export class WebsiteButtonFontWeightRow extends BaseOptionComponent {
    static template = "website.WebsiteButtonFontWeightRow";
    static dependencies = ["themeTab"];
    static components = { FontWeightPicker };

    setup() {
        super.setup();
        this.state = useDomState(async (el) => {
            const [fontName] = getComputedStyle(el).fontFamily.split(",");
            const weights = await this.dependencies.themeTab.getFontWeights(fontName.trim());
            return { weights: weights.length ? weights : DEFAULT_FONT_WEIGHTS };
        });
    }
}

/**
 * [PROP] The Hover Effect and On Click Effect rows of one button. A button
 * with no effect class follows the theme's effect, shown as the select's
 * label; the × removes a class that differs from it.
 */
export class ButtonEffectRows extends EffectRows {
    static template = "website.ButtonEffectRows";
    static components = { ResetToDefaultSelect };

    setup() {
        super.setup();
        this.resetRows = Object.fromEntries(
            this.kinds.map((kind) => [
                kind,
                {
                    value: (el) => this.getEffect(el, kind),
                    defaultValue: () => this.getThemeEffect(kind),
                    resetProps: ({ value }) => ({
                        classAction: EFFECTS[kind].classPrefix + value,
                        inverseAction: true,
                    }),
                },
            ])
        );
    }

    itemProps(effect, item) {
        return { classAction: effect.classPrefix + item.value };
    }

    /**
     * [PROP] The label of the applied effect: the button's, else the theme's.
     */
    getLabel(kind, { value, defaultValue }) {
        const effect = value || defaultValue;
        return EFFECTS[kind].items.find((item) => item.value === effect)?.label || effect;
    }

    getThemeEffect(kind) {
        // [PROP] A plain read, not getWebsiteVariableValue: an effect is a
        // word ('darken'), never another variable's name.
        return getThemeButtonValue(this.document, "", EFFECTS[kind].variable);
    }

    /**
     * [PROP] @param {HTMLElement} el the button
     * @param {"hover"|"click"} kind
     * @returns {string} the effect of the button's class, "" if none
     */
    getEffect(el, kind) {
        const { classPrefix, items } = EFFECTS[kind];
        return items.find(({ value }) => el.classList.contains(classPrefix + value))?.value || "";
    }
}

/**
 * [PROP] Website's Custom look: font sizes stay responsive (Bootstrap's RFS,
 * `rfs()`), from the theme's font size of the button's type and size.
 */
export class WebsiteCustomButtonLook extends CustomButtonLook {
    // A fixed inline font size is copied as is on the switch to Custom.
    // [PROP] A Custom button has no type value (`--btn-custom-font-size*`):
    // it falls back to the shared one, which `.btn-lg` sets.
    /**
     * [PROP] The inline `min()` value, else the theme value, never the
     * computed size, which the viewport shrinks (the builder's mobile view).
     * An inline font size that isn't a `min()` (old content, code view) gives
     * none: the computed one.
     */
    readFontSize(inlineValue) {
        return inlineValue ? parseRfs(inlineValue) : getThemeFontSize(this.el);
    }

    /** [PROP] `fontSize` converted first, as `rfs()` keeps the unit it gets. */
    savedLength(style, value, fontSize) {
        return style === "font-size" && fontSize
            ? rfs(convertLength(this.el, fontSize, this.config.saveUnit))
            : super.savedLength(style, value, fontSize);
    }

    writtenFontSize(value) {
        return value && rfs(value);
    }
}

/**
 * [PROP] Website's Custom Style panel: html_builder's rows with the button's
 * Font Family, its font's weights instead of Normal / Bold, and Margin.
 * WebsiteButtonStyleOption shows it instead of CustomButtonPanel.
 */
export class WebsiteCustomButtonPanel extends CustomButtonPanel {
    static template = "website.WebsiteCustomButtonPanel";
    static components = {
        ...CustomButtonPanel.components,
        WebsiteButtonFontFamilyRow,
        WebsiteButtonFontWeightRow,
    };
    inputs = BUTTON_PANEL_INPUTS;
}

/**
 * [PROP] Website's button style config for html_builder's button option:
 * lengths in rem, responsive font sizes from the theme, a bare button shows its
 * type's Style on Theme > Button, the margin of a Custom button.
 */
export class WebsiteButtonStylePlugin extends Plugin {
    static id = "websiteButtonStyle";
    resources = {
        builder_actions: { WebsiteButtonMarginAction },
        button_style_config: {
            saveUnit: "rem",
            CustomLook: WebsiteCustomButtonLook,
            defaultShape: getDefaultShape,
            // [PROP] A × back to the theme's Style of the button's type.
            shapeReset: true,
            customOnlyStyles: MARGIN_STYLES,
        },
    };
}

registry.category("website-plugins").add(WebsiteButtonStylePlugin.id, WebsiteButtonStylePlugin);

/**
 * [PROP] html_builder's button option with website's Custom Style panel
 * (WebsiteCustomButtonPanel) and the Hover and On Click effects after Style.
 * Used on every website button, add to cart included.
 */
export class WebsiteButtonStyleOption extends ButtonStyleOption {
    static id = "website_button_style_option";
    static template = "website.WebsiteButtonStyleOption";
    static components = {
        ...ButtonStyleOption.components,
        CustomButtonPanel: WebsiteCustomButtonPanel,
        ButtonEffectRows,
    };
    /**
     * [PROP] The edit icon of Primary / Secondary opens the type's panel of
     * Theme > Button, where its look is set, instead of Theme > Colors.
     */
    getThemeTarget(buttonType) {
        return { targetRowId: getThemeButtonRowId(buttonType) };
    }
}

registry.category("website-options").add(WebsiteButtonStyleOption.id, WebsiteButtonStyleOption);
