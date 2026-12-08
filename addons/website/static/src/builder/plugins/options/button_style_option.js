import { ButtonStyleOption } from "@html_builder/plugins/button_style_option";
import { Plugin } from "@html_editor/plugin";
import { getButtonShape, getButtonSize, getButtonType } from "@html_editor/utils/button_style";
import { registry } from "@web/core/registry";
import { ButtonEffectRows } from "../button_effect_rows";
import { ButtonFontWeightOption, MARGIN_ROW } from "../button_style_rows";
import {
    getThemeButtonStyle,
    getThemeButtonValue,
    THEME_BUTTON_TYPES,
} from "../customize_website_plugin";
import { ThemeButtonStyleRow } from "../theme/theme_button_option";
import { ThemeResetSelect } from "../theme_reset_select";

/**
 * [PROP] The theme's font size of a button's type and size (`--btn-primary-font-size-lg`),
 * else the shared one (`--btn-font-size-lg`); "" if the theme has none.
 *
 * @param {HTMLElement} el
 * @returns {string}
 */
export function getThemeFontSize(el) {
    return getThemeButtonValue(el.ownerDocument, getButtonType(el), "font-size", {
        size: getButtonSize(el),
        fallback: true,
    });
}

/**
 * [PROP] The Style a button with no style class shows: its type's Style on
 * Theme > Button, else Fill.
 *
 * @param {HTMLElement} el
 * @returns {"fill"|"outline"}
 */
export function getDefaultShape(el) {
    const type = getButtonType(el);
    return THEME_BUTTON_TYPES.some(({ id }) => id === type)
        ? getThemeButtonStyle(el.ownerDocument, type)
        : "fill";
}

/**
 * [PROP] Website's button style config for html_builder's button option:
 * lengths in rem, responsive font sizes from the theme, a bare button shows its
 * type's Style on Theme > Button. Website's button style rows: the Margin row,
 * the font's weights in the Custom panel, the theme's fonts, weights and border
 * color on Theme > Button.
 */
export class WebsiteButtonStylePlugin extends Plugin {
    static id = "websiteButtonStyle";
    resources = {
        button_style_config: {
            saveUnit: "rem",
            themeFontSize: getThemeFontSize,
            defaultShape: getDefaultShape,
        },
        button_style_rows: [
            { ...MARGIN_ROW, after: "padding", scopes: ["website_custom", "theme"] },
            { id: "fontWeight", scopes: ["website_custom"], Component: ButtonFontWeightOption },
            ...["fontFamily", "fontWeight", "border"].map((id) => ({
                id,
                scopes: ["theme"],
                Component: ThemeButtonStyleRow,
            })),
        ],
    };
}

registry.category("website-plugins").add(WebsiteButtonStylePlugin.id, WebsiteButtonStylePlugin);

/**
 * [PROP] html_builder's button option with website's rows: the font's
 * weights and Margin in the Custom panel, the Hover and On Click effects after
 * Style. A subclass with its own template, not an xpath on
 * html_builder.ButtonStyleOption, so that the other button options (add to
 * cart) don't get these rows.
 */
export class WebsiteButtonStyleOption extends ButtonStyleOption {
    static id = "website_button_style_option";
    static template = "website.WebsiteButtonStyleOption";
    static components = {
        ...ButtonStyleOption.components,
        ButtonEffectRows,
        ThemeResetSelect,
    };
    rowScopes = [...this.rowScopes, "website_custom"];
    getDefaultShape = getDefaultShape;

    /**
     * [PROP] The button's own Style class, "" if none. A Custom button has no
     * theme Style to reset to: "" too.
     */
    getOwnShape(el) {
        return getButtonType(el) === "custom" ? "" : getButtonShape(el);
    }

    getShapeResetProps({ themeValue }) {
        return { action: "buttonStyleAction", actionParam: "shape", actionValue: themeValue };
    }
}

registry.category("website-options").add(WebsiteButtonStyleOption.id, WebsiteButtonStyleOption);
