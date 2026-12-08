/** [PROP] Plain helpers of website's button styles: the theme's button values, the effects. */

import { BUTTON_ROW_INPUTS } from "@html_builder/plugins/button_style/utils";
import { getButtonSize, getButtonType } from "@html_editor/utils/button_style";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { _t } from "@web/core/l10n/translation";

// [PROP] Plain functions, not plugin methods: html_builder's button style
// config callbacks get a button, not the plugin.
/**
 * [PROP] The button types with their own values on Theme > Button.
 */
export const THEME_BUTTON_TYPES = [
    { id: "primary", label: _t("Primary Style") },
    { id: "secondary", label: _t("Secondary Style") },
];

/**
 * [PROP] The theme's value of a button type (`--btn-primary-font-size-lg`),
 * unquoted; with `fallback`, the shared one (`--btn-font-size-lg`) when the
 * type has none. No type: the shared one.
 *
 * @param {Document} document
 * @param {string} type e.g. "primary", "" for the shared value
 * @param {string} key e.g. "font-size"
 * @param {Object} [options]
 * @param {string} [options.size] "sm", "lg" or "" (none)
 * @param {boolean} [options.fallback]
 * @returns {string} "" if the theme has none
 */
export function getThemeButtonValue(document, type, key, { size = "", fallback = false } = {}) {
    const htmlStyle = getHtmlStyle(document);
    const suffix = size ? `-${size}` : "";
    const read = (name) => getCSSVariableValue(name, htmlStyle).replace(/['"]/g, "");
    return (
        (type && read(`btn-${type}-${key}${suffix}`)) ||
        (!type || fallback ? read(`btn-${key}${suffix}`) : "")
    );
}

// [PROP] A legacy `btn-<type>-flat` flag (theme_enark, theme_linea) is
// ignored: a theme with only it shows Fill.
/**
 * [PROP] The theme's Style of a button type (Theme > Button): "fill" or "outline".
 *
 * @param {Document} document
 * @param {string} type "primary" or "secondary"
 */
export function getThemeButtonStyle(document, type) {
    return getThemeButtonValue(document, type, "outline") === "true" ? "outline" : "fill";
}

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
 * [PROP] The `highlightId` of a type's row on Theme > Button.
 */
export function getThemeButtonRowId(btnType) {
    return `theme_btn_${btnType}`;
}

/**
 * [PROP] The inputs of the button panels' rows (Custom panel, Theme > Button):
 * html_builder's, and Margin.
 */
export const BUTTON_PANEL_INPUTS = {
    ...BUTTON_ROW_INPUTS,
    margin: [
        { prop: "margin-y", tooltip: _t("Vertical margin"), icon: "height", min: 0 },
        { prop: "margin-x", tooltip: _t("Horizontal margin"), icon: "arrow_range", min: 0 },
    ],
};

export const EFFECTS = {
    hover: {
        label: _t("Hover Effect"),
        classPrefix: "o_btn_hover_",
        variable: "hover-effect",
        items: [
            { value: "none", label: _t("None") },
            { value: "darken", label: _t("Darken") },
            { value: "lighter", label: _t("Lighter") },
            { value: "lift", label: _t("Lift and Shadow") },
        ],
    },
    click: {
        label: _t("On Click Effect"),
        classPrefix: "o_btn_click_",
        variable: "click-effect",
        items: [
            { value: "none", label: _t("None") },
            { value: "ripple", label: _t("Ripple") },
        ],
    },
};
