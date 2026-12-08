import { withoutTransition } from "@html_builder/core/core_builder_action_plugin";
import { CSS_SHORTHANDS } from "@html_builder/utils/utils_css";
import { convertCSSColorToRgba, getContrastingColor } from "@web/core/utils/colors";
import { isOutline, PALETTE_CLASS } from "@html_editor/utils/button_style";
import {
    convertLength,
    getComputedValues,
    PADDING_STYLES,
    setStyleWithoutTransition,
} from "./utils";

// [PROP] Longhands, so that each value is a single length that can be
// converted.
const SIDES = ["top", "right", "bottom", "left"];
const BORDER_WIDTH_STYLES = CSS_SHORTHANDS["border-width"];
const SIZE_STYLES = [
    ...Object.values(PADDING_STYLES).flat(),
    "font-size",
    ...CSS_SHORTHANDS["border-radius"],
    ...BORDER_WIDTH_STYLES,
];
// [PROP] A button switched to Custom keeps these inline as they are.
// `border` comes first, so that the longhands collapse into it.
const CUSTOM_COPIED_STYLES = [
    "border",
    "color",
    "background-color",
    "background-image",
    ...CSS_SHORTHANDS["border-color"],
    ...CSS_SHORTHANDS["border-style"],
    "font-family",
    "font-weight",
    "font-style",
    "text-decoration-line",
];
// [PROP] A button switched to Custom keeps these inline only where its
// type's value differs from bare `.btn`'s.
const CUSTOM_DIFF_STYLES = [...SIZE_STYLES, "text-transform", "letter-spacing"];

/**
 * [PROP] The text color an Outline Custom button shows on hover, over its
 * fill: its Fill look, as a theme Outline button (html_editor.common.scss).
 */
export const HOVER_COLOR = "--o-btn-custom-hover-color";

/** [PROP] The computed color `prop` of `el`, "" when it is transparent. */
function getShownColor(el, prop) {
    const color = getComputedValues(el, [prop])[prop];
    return convertCSSColorToRgba(color)?.opacity ? color : "";
}

/**
 * [PROP] The color of the first border side `el` shows (a width, a style, a
 * color that isn't transparent), "" when it shows none.
 */
function getShownBorderColor(el) {
    const values = getComputedValues(
        el,
        SIDES.flatMap((side) => ["width", "style"].map((prop) => `border-${side}-${prop}`))
    );
    const side = SIDES.find(
        (side) =>
            parseFloat(values[`border-${side}-width`]) &&
            values[`border-${side}-style`] !== "none" &&
            getShownColor(el, `border-${side}-color`)
    );
    return side ? getShownColor(el, `border-${side}-color`) : "";
}

/** [PROP] The shown fill color of `el`, "" when it is transparent. */
function getComputedFill(el) {
    return withoutTransition(el, () => getShownColor(el, "background-color"));
}

/**
 * [PROP] Reads the computed `styles` before and after `setClass`, the
 * latter with no inline value of them left, and passes them to `write`. With
 * `keepInline: false`, `before` has no inline value of them either. All of it
 * runs without transition, so that a `.btn` transition doesn't fade the
 * written values in from the last flushed state.
 */
function readStylesAroundClassChange(el, styles, setClass, write, { keepInline = true } = {}) {
    withoutTransition(el, () => {
        if (!keepInline) {
            for (const style of styles) {
                el.style.removeProperty(style);
            }
        }
        const before = getComputedValues(el, styles);
        setClass();
        for (const style of styles) {
            el.style.removeProperty(style);
        }
        const after = getComputedValues(el, styles);
        write(before, after);
        // [PROP] Flush, so that the written values are the start state once
        // the transition is back.
        getComputedValues(el, styles);
    });
}

/**
 * [PROP] The inline look of a Custom button: copied on the switch to Custom,
 * rewritten on a Size or Style change, cleared when leaving Custom. The button
 * style config's `CustomLook`; subclasses change how font sizes are read and
 * written.
 */
export class CustomButtonLook {
    /** [PROP] Saved in px whatever the `saveUnit`, as the Border row writes them. */
    pxStyles = BORDER_WIDTH_STYLES;

    /**
     * @param {HTMLElement} el
     * @param {Object} config the button style config
     */
    constructor(el, config) {
        this.el = el;
        this.config = config;
        this.sizeStyles = [...CUSTOM_DIFF_STYLES, ...config.customOnlyStyles];
    }

    /**
     * [PROP] The font size a Custom font size is saved from, given the inline
     * one; "" for the computed one (here, always; subclasses may differ).
     *
     * @param {string} inlineValue
     * @returns {string}
     */
    readFontSize(inlineValue) {
        return "";
    }

    /**
     * [PROP] The value of `style` to write, in the config's `saveUnit`;
     * `pxStyles` stay in px. `fontSize`: readFontSize's, which `super` ignores.
     */
    savedLength(style, value, fontSize) {
        if (this.pxStyles.includes(style)) {
            return value;
        }
        return convertLength(this.el, value, this.config.saveUnit);
    }

    /** [PROP] The inline font size written for `value`; `value` here. */
    writtenFontSize(value) {
        return value;
    }

    /** [PROP] The switch to Custom: the button keeps its look inline. */
    copyTypeLook(setClass) {
        const el = this.el;
        const styles = [...CUSTOM_COPIED_STYLES, ...this.sizeStyles];
        const inlineFontSize = el.style.getPropertyValue("font-size");
        const fontSize = this.readFontSize(inlineFontSize);
        // [PROP] An Outline type shows its Fill look on hover only: Bootstrap's
        // hover variables hold it.
        const hover = getComputedValues(el, ["--btn-hover-bg", "--btn-hover-color"]);
        readStylesAroundClassChange(el, styles, setClass, (before, after) => {
            for (const style of CUSTOM_COPIED_STYLES) {
                if (style !== "background-image" || before[style] !== "none") {
                    el.style.setProperty(style, before[style]);
                }
            }
            const hoverFill = hover["--btn-hover-bg"].trim();
            if (isOutline(el) && hoverFill) {
                el.style.setProperty("background-color", hoverFill);
                el.style.setProperty(HOVER_COLOR, hover["--btn-hover-color"].trim());
            }
            if (SIDES.every((side) => before[`border-${side}-style`] === "none")) {
                el.style.setProperty("border-style", "solid");
            }
            for (const style of this.sizeStyles) {
                // [PROP] An inline font size is always written: equal to
                // the Custom size in this view, it may differ in another. A
                // Custom-only style of 0 (any unit) that bare `.btn` lacks is
                // none.
                const isNone =
                    this.config.customOnlyStyles.includes(style) &&
                    parseFloat(before[style]) === 0 &&
                    after[style] === "";
                if (
                    (before[style] !== after[style] && !isNone) ||
                    (style === "font-size" && inlineFontSize)
                ) {
                    el.style.setProperty(style, this.savedLength(style, before[style], fontSize));
                } else if (BORDER_WIDTH_STYLES.includes(style)) {
                    // [PROP] Already set by the `border` shorthand above.
                    // Removing the longhand keeps its `border-image: initial`,
                    // so that a width set later collapses into `border` again.
                    el.style.removeProperty(style);
                }
            }
        });
    }

    /**
     * [PROP] A Size or Style change of a Custom button. Fill <-> Outline
     * adapts the text color.
     */
    followClassChange(setClass) {
        const el = this.el;
        const wasOutline = isOutline(el);
        // [PROP] computeButtonClasses drops the palette color classes, but a
        // Custom button keeps its palette fill on a Size / Style change, and its
        // palette text color unless Fill <-> Outline adapts the text.
        const keptClasses = [...el.classList].filter((cls) => PALETTE_CLASS.test(cls));
        // [PROP] The fill shown before Fill -> Outline: a palette fill is a
        // class, hidden once Outline.
        const fillBefore = !wasOutline && getComputedFill(el);
        const textBefore = !wasOutline && getComputedValues(el, ["color"]).color;
        const setKeptClass = () => {
            setClass();
            const adaptsText = isOutline(el) !== wasOutline;
            el.classList.add(...keptClasses.filter((cls) => !adaptsText || cls.startsWith("bg-")));
        };
        // [PROP] Only the values the new size or shape changes are
        // written again. The others stay, e.g. a padding typed by hand.
        const kept = Object.fromEntries(
            SIZE_STYLES.map((style) => [style, el.style.getPropertyValue(style)])
        );
        readStylesAroundClassChange(
            el,
            SIZE_STYLES,
            setKeptClass,
            (before, after) => {
                // [PROP] Read with the new size, with no inline value left.
                const fontSize = this.readFontSize("");
                for (const style of SIZE_STYLES) {
                    let newValue = kept[style];
                    if (after[style] !== before[style]) {
                        newValue = this.savedLength(style, after[style], fontSize);
                    }
                    el.style.setProperty(style, newValue);
                }
            },
            { keepInline: false }
        );
        this.adaptColorsToShape(wasOutline, fillBefore, textBefore);
    }

    /**
     * [PROP] An Outline Custom button shows no fill, so its text takes its
     * border color, as Bootstrap's Outline does. With no border shown, it gets
     * one in the color of its former fill, and its text takes it too. Back to
     * Fill, the border color becomes the fill (the former fill when the border
     * is transparent), and the text becomes black or white, the most readable
     * on it. Outline keeps the Fill text for the hover, over the fill.
     */
    adaptColorsToShape(wasOutline, fillBefore, textBefore) {
        const el = this.el;
        const isNowOutline = isOutline(el);
        if (isNowOutline === wasOutline) {
            return;
        }
        const borderColor = getShownBorderColor(el);
        if (isNowOutline) {
            if (fillBefore) {
                el.style.setProperty(HOVER_COLOR, textBefore);
            }
            const color = borderColor || fillBefore;
            if (!color) {
                return;
            }
            setStyleWithoutTransition(el, "color", color);
            if (!borderColor) {
                const width = parseFloat(
                    getComputedValues(el, ["border-top-width"])["border-top-width"]
                );
                setStyleWithoutTransition(el, "border", `${width || 1}px solid ${color}`);
            }
            return;
        }
        el.style.removeProperty(HOVER_COLOR);
        let fill = borderColor;
        if (fill) {
            // [PROP] A theme fill is a class (`!important`), and a gradient
            // hides the color: both go.
            el.classList.remove(
                ...[...el.classList].filter(
                    (cls) => PALETTE_CLASS.test(cls) && cls.startsWith("bg-")
                )
            );
            el.style.removeProperty("background-image");
            setStyleWithoutTransition(el, "background-color", fill);
        } else {
            fill = getComputedFill(el);
        }
        if (fill) {
            setStyleWithoutTransition(el, "color", getContrastingColor(fill));
        }
    }

    /** [PROP] Every inline value of the look goes. */
    clearAll() {
        const el = this.el;
        withoutTransition(el, () => {
            for (const style of [...CUSTOM_COPIED_STYLES, ...this.sizeStyles]) {
                el.style.removeProperty(style);
            }
            el.style.removeProperty(HOVER_COLOR);
        });
        this.removeEmptyStyle();
    }

    removeEmptyStyle() {
        if (!this.el.getAttribute("style")) {
            this.el.removeAttribute("style");
        }
    }
}
