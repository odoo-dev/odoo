/**
 * [PROP] Plain helpers of the button style option: reading and converting a
 * button's computed styles; the items and inputs of its rows.
 */

import { withoutTransition } from "@html_builder/core/core_builder_action_plugin";
import { convertNumericToUnit, getHtmlStyle } from "@html_editor/utils/formatting";
import { _t } from "@web/core/l10n/translation";

/** [PROP] The padding sides each padding input sets: padding-y sets top and bottom. */
export const PADDING_STYLES = {
    "padding-y": ["padding-top", "padding-bottom"],
    "padding-x": ["padding-left", "padding-right"],
};

/** [PROP] The Text Style row's items. */
export const TEXT_STYLE_ITEMS = [
    { value: "none", label: _t("Normal") },
    { value: "uppercase", label: _t("Uppercase") },
];

/** [PROP] The Font Weight row's weights, for a font whose weights are unknown. */
export const DEFAULT_FONT_WEIGHTS = [
    { value: 400, label: _t("Normal") },
    { value: 700, label: _t("Bold") },
];

/** [PROP] The inputs of the button style panels' ButtonSizedRows. */
export const BUTTON_ROW_INPUTS = {
    fontSize: [{ prop: "font-size" }],
    roundCorners: [{ prop: "border-radius" }],
    padding: [
        { prop: "padding-y", tooltip: _t("Vertical padding"), icon: "height", min: 0 },
        { prop: "padding-x", tooltip: _t("Horizontal padding"), icon: "arrow_range", min: 0 },
    ],
};

export function setStyleWithoutTransition(el, style, value) {
    withoutTransition(el, () => el.style.setProperty(style, value));
}

export function getComputedValues(el, styles) {
    const computedStyle = el.ownerDocument.defaultView.getComputedStyle(el);
    return Object.fromEntries(
        styles.map((style) => [style, computedStyle.getPropertyValue(style)])
    );
}

/** [PROP] `value` (px) in `saveUnit`; a value in another unit stays as is. */
export function convertLength(el, value, saveUnit) {
    if (!saveUnit || saveUnit === "px" || !value.endsWith("px")) {
        return value;
    }
    const converted = convertNumericToUnit(
        parseFloat(value),
        "px",
        saveUnit,
        getHtmlStyle(el.ownerDocument)
    );
    // [PROP] 4 decimals: a whole px value is n/16 rem at a 16px root
    // (11px = 0.6875rem); fewer would change it (0.688rem = 11.008px).
    return `${parseFloat(converted.toFixed(4))}${saveUnit}`;
}
