import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { BuilderColorPicker } from "@html_builder/core/building_blocks/builder_colorpicker";
import { BuilderSelect } from "@html_builder/core/building_blocks/builder_select";
import { BuilderSelectItem } from "@html_builder/core/building_blocks/builder_select_item";
import { BuilderNumberInput } from "@html_builder/core/building_blocks/builder_number_input";
import { BuilderAction } from "@html_builder/core/builder_action";
import { StyleAction, withoutTransition } from "@html_builder/core/core_builder_action_plugin";
import { CSS_SHORTHANDS, parseRfs, rfs } from "@html_builder/utils/utils_css";
import { HighlightThemeRowPlugin } from "@html_builder/sidebar/highlight_theme_row_plugin";
import { Plugin, shared } from "@html_editor/plugin";
import {
    convertNumericToUnit,
    getHtmlStyle,
} from "@html_editor/utils/formatting";
import { usePlugin } from "@odoo/owl";
import { convertCSSColorToRgba, getContrastingColor } from "@web/core/utils/colors";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { BuilderSlidingPanel } from "@html_builder/core/building_blocks/builder_sliding_panel";
import {
    AXIS_LONGHANDS,
    ButtonInlineStyleAction,
    ButtonStyleRows,
    setStyleWithoutTransition,
} from "@html_builder/plugins/button_style/button_style_rows";
import {
    BUTTON_SHAPES,
    BUTTON_SIZES,
    BUTTON_TYPES,
    computeButtonClasses,
    getButtonShape,
    getButtonSize,
    getButtonType,
} from "@html_editor/utils/button_style";

/**
 * [PROP] The button style config, merged from the `button_style_config` resources:
 * - `saveUnit`: the unit the lengths of a Custom button are saved in;
 * - `defaultShape(el)`: the Style a button with no style class shows ("fill" |
 *   "outline"); picking it removes the class;
 * - `themeFontSize(el)`: the theme's font size of a button's type and size; given,
 *   Custom font sizes stay responsive (Bootstrap's RFS, `rfs()`), from it.
 */
export class ButtonStyleOptionPlugin extends Plugin {
    static id = "buttonStyleOption";
    static shared = shared(["getConfig"]);
    resources = {
        builder_actions: {
            ButtonStyleAction,
            ButtonFillColorAction,
            ButtonInlineStyleAction,
            ButtonTextColorAction,
        },
    };

    setup() {
        this.buttonConfig = Object.assign(
            { saveUnit: "px", defaultShape: () => "fill" },
            ...this.getResource("button_style_config")
        );
    }

    getConfig() {
        return this.buttonConfig;
    }
}

export class ButtonStyleOption extends BaseOptionComponent {
    static id = "button_style_option";
    static template = "html_builder.ButtonStyleOption";
    static dependencies = ["buttonStyleOption"];
    static components = {
        BuilderColorPicker,
        BuilderSelect,
        BuilderSelectItem,
        BuilderNumberInput,
        BuilderSlidingPanel,
        ButtonStyleRows,
    };
    buttonSizesData = BUTTON_SIZES;
    buttonShapesData = BUTTON_SHAPES;
    buttonTypesData = BUTTON_TYPES;
    // [PROP] The scopes of the Custom panel's `button_style_rows` resources.
    rowScopes = ["custom"];

    setup() {
        super.setup();
        this.highlightThemeRow = usePlugin(HighlightThemeRowPlugin);
        this.state = useDomState((el) => ({
            buttonCombinationClass: this.findColorCombination(el),
            currentButtonType: getButtonType(el),
        }));
        this.saveUnit = this.dependencies.buttonStyleOption.getConfig().saveUnit;
        this.customPanelLabel = _t("Custom Style");
    }

    getEditAction(buttonType) {
        return {
            onClick: () =>
                this.highlightThemeRow.openThemeOption({
                    presetId: parseInt(this.state.buttonCombinationClass.replace("o_cc", "")),
                    targetRowId: `btn-${buttonType}`,
                }),
        };
    }

    findColorCombination(el) {
        // Crawl the DOM upwards until a cc class is found, otherwise return cc1
        const ccClasses = ["o_cc1", "o_cc2", "o_cc3", "o_cc4", "o_cc5"];
        const ccSelector = ccClasses.map((cls) => `.${cls}`).join(",");
        const ccElement = el.closest(ccSelector);
        if (!ccElement) {
            return ccClasses[0];
        }
        const matchedClass = ccClasses.find((cls) => ccElement.classList?.contains(cls));
        return matchedClass;
    }
}

// [PROP] Longhands, so that each value is a single length that can be
// converted.
const SIDES = ["top", "right", "bottom", "left"];
const PADDING_STYLES = [...AXIS_LONGHANDS["padding-y"], ...AXIS_LONGHANDS["padding-x"]];
const BORDER_WIDTH_STYLES = CSS_SHORTHANDS["border-width"];
const SIZE_STYLES = [
    ...PADDING_STYLES,
    "font-size",
    ...CSS_SHORTHANDS["border-radius"],
    ...BORDER_WIDTH_STYLES,
];
// [PROP] A button switched to Custom keeps these inline as they are.
// `border` comes first, so that the longhands collapse into it.
const CUSTOM_COLOR_STYLES = [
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
// [PROP] Website's margin variables. Only Custom has a Margin row, so
// leaving Custom always clears them.
const MARGIN_STYLES = [...AXIS_LONGHANDS["margin-y"], ...AXIS_LONGHANDS["margin-x"]];
// [PROP] A button switched to Custom keeps these inline only where its
// type's value differs from bare `.btn`'s.
const CUSTOM_SIZE_STYLES = [...SIZE_STYLES, "text-transform", "letter-spacing", ...MARGIN_STYLES];
const SHORTHAND_GROUPS = [
    PADDING_STYLES,
    ...["border-width", "border-style", "border-color", "border-radius"].map(
        (shorthand) => CSS_SHORTHANDS[shorthand]
    ),
];

export class ButtonStyleAction extends BuilderAction {
    static id = "buttonStyleAction";
    static dependencies = ["buttonStyleOption"];

    get buttonConfig() {
        return this.dependencies.buttonStyleOption.getConfig();
    }

    apply({ editingElement: el, params, value }) {
        const mode = params.mainParam;
        const classes = this.getNewClasses(el, mode, value);
        const setClass = () => {
            el.className = computeButtonClasses(el, classes);
        };
        if (mode === "type" && value === "custom") {
            this.copyLookToCustom(el, setClass);
        } else if (mode === "type") {
            this.leaveCustom(el, value, setClass);
        } else if (getButtonType(el) === "custom") {
            this.rewriteCustomSize(el, setClass, mode === "shape");
        } else {
            setClass();
        }
    }

    /** The type, size and shape class names of `el`; no shape is "". */
    getClasses(el) {
        return { type: getButtonType(el), size: getButtonSize(el), shape: getButtonShape(el) };
    }

    /** The classes of `el` once its `mode` (type, size or shape) is `value`. */
    getNewClasses(el, mode, value) {
        const { defaultShape } = this.buttonConfig;
        const classes = { ...this.getClasses(el), [mode]: value };
        if (mode === "shape" && value === defaultShape(el)) {
            classes.shape = "";
        } else if (mode === "type" && value === "custom" && !classes.shape) {
            // [PROP] A bare button keeps its theme Style as a class. Fill is
            // Custom's default Style, so it stays bare (`btn-custom`).
            classes.shape = defaultShape(el) === "outline" ? "outline" : "";
        }
        return classes;
    }

    copyLookToCustom(el, setClass) {
        const { saveUnit, themeFontSize } = this.buttonConfig;
        const styles = [...CUSTOM_COLOR_STYLES, ...CUSTOM_SIZE_STYLES];
        // [PROP] The font size is the inline `min()` value, else the
        // theme value, never the computed size, which the viewport shrinks
        // (the builder's mobile view).
        const inlineFontSize = el.style.getPropertyValue("font-size");
        const fontSize =
            themeFontSize && (inlineFontSize ? parseRfs(inlineFontSize) : themeFontSize(el));
        this.readAround(el, styles, setClass, (before, after) => {
            for (const style of CUSTOM_COLOR_STYLES) {
                if (style !== "background-image" || before[style] !== "none") {
                    el.style.setProperty(style, before[style]);
                }
            }
            if (SIDES.every((side) => before[`border-${side}-style`] === "none")) {
                el.style.setProperty("border-style", "solid");
            }
            for (const style of CUSTOM_SIZE_STYLES) {
                // [PROP] An inline font size is always written: equal to
                // the Custom size in this view, it may differ in another. A
                // margin variable of 0 (any unit) is no margin.
                const noMargin =
                    style.startsWith("--btn-margin-") &&
                    parseFloat(before[style]) === 0 &&
                    after[style] === "";
                if (
                    (before[style] !== after[style] && !noMargin) ||
                    (style === "font-size" && inlineFontSize)
                ) {
                    el.style.setProperty(
                        style,
                        this.savedLength(el, style, before[style], fontSize, saveUnit)
                    );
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
     * [PROP] A Size or Style change of a Custom button. With
     * `isShapeChange`, Fill <-> Outline adapts the text color.
     */
    rewriteCustomSize(el, setClass, isShapeChange) {
        const { saveUnit, themeFontSize } = this.buttonConfig;
        const wasOutline = el.classList.contains("btn-outline-custom");
        // [PROP] computeButtonClasses drops the theme color classes, but a
        // Custom button keeps its theme fill on a Size / Style change, and its theme
        // text color unless Fill <-> Outline adapts the text.
        const keptClasses = [...el.classList].filter((cls) =>
            /^(text|bg)-(o-color-\d|\d{3})$/.test(cls)
        );
        // [PROP] The fill shown before Fill -> Outline: a theme fill is a
        // class, hidden once Outline.
        const fillBefore = isShapeChange && !wasOutline && this.getComputedFill(el);
        const setKeptClass = () => {
            setClass();
            const adaptsText = el.classList.contains("btn-outline-custom") !== wasOutline;
            el.classList.add(
                ...keptClasses.filter((cls) => !adaptsText || cls.startsWith("bg-"))
            );
        };
        // [PROP] Only the values the new size or shape changes are
        // written again. The others stay, e.g. a padding typed by hand.
        const kept = Object.fromEntries(
            SIZE_STYLES.map((style) => [style, el.style.getPropertyValue(style)])
        );
        for (const style of SIZE_STYLES) {
            el.style.removeProperty(style);
        }
        this.readAround(el, SIZE_STYLES, setKeptClass, (before, after) => {
            // [PROP] The theme value of the new size, not the computed
            // one, which the viewport shrinks (the builder's mobile view).
            const fontSize = themeFontSize && themeFontSize(el);
            for (const style of SIZE_STYLES) {
                let newValue = kept[style];
                if (after[style] !== before[style]) {
                    newValue = this.savedLength(el, style, after[style], fontSize, saveUnit);
                }
                el.style.setProperty(style, newValue);
            }
        });
        if (isShapeChange) {
            this.adaptCustomTextColor(el, wasOutline, fillBefore);
        }
    }

    /** [PROP] Any type change but to Custom clears the inline look. */
    leaveCustom(el, type, setClass) {
        const compare = getButtonType(el) === "custom" && type !== "link";
        this.clearCustomLook(el, compare ? setClass : undefined);
        setClass();
    }

    /**
     * [PROP] An Outline Custom button shows no fill, so its text takes its
     * border color, as Bootstrap's Outline does (its fill color when the border
     * is transparent). Back to Fill, the text becomes black or white, the most
     * readable on the fill; with no fill, the border color becomes the fill.
     */
    adaptCustomTextColor(el, wasOutline, fillBefore) {
        const isOutline = el.classList.contains("btn-outline-custom");
        if (getButtonType(el) !== "custom" || isOutline === wasOutline) {
            return;
        }
        // [PROP] The shown fill (inline or a theme class), read while the
        // button is Fill.
        let fill = isOutline ? fillBefore : this.getComputedFill(el);
        if (!fill && !isOutline) {
            fill = this.getShownColor(el, "border-top-color");
            if (fill) {
                setStyleWithoutTransition(el, "background-color", fill);
            }
        }
        let color = fill && !isOutline ? getContrastingColor(fill) : "";
        if (isOutline) {
            color = this.getShownColor(el, "border-top-color") || fill;
        }
        if (color) {
            setStyleWithoutTransition(el, "color", color);
        }
    }

    /**
     * [PROP] Reads the computed `styles` before and after `setClass`, the
     * latter with no inline value of them left, and passes them to `write`. All
     * of it runs without transition, so that a `.btn` transition doesn't fade
     * the written values in from the last flushed state.
     */
    readAround(el, styles, setClass, write) {
        withoutTransition(el, () => {
            const before = this.getComputedValues(el, styles);
            setClass();
            for (const style of styles) {
                el.style.removeProperty(style);
            }
            const after = this.getComputedValues(el, styles);
            write(before, after);
            // [PROP] Flush, so that the written values are the start state once
            // the transition is back.
            this.getComputedValues(el, styles);
        });
    }

    /**
     * [PROP] The value of `style` to write, in `saveUnit`. With a theme
     * `fontSize`, the font size is responsive, from it (converted first, as
     * `rfs()` keeps the unit it gets).
     */
    savedLength(el, style, value, fontSize, saveUnit) {
        return style === "font-size" && fontSize
            ? rfs(this.convertLength(el, fontSize, saveUnit))
            : this.convertLength(el, value, saveUnit);
    }

    /** [PROP] The shown fill color of `el`, "" when it is transparent. */
    getComputedFill(el) {
        return withoutTransition(el, () => this.getShownColor(el, "background-color"));
    }

    /** [PROP] The computed color `prop` of `el`, "" when it is transparent. */
    getShownColor(el, prop) {
        const color = this.getComputedValues(el, [prop])[prop];
        return convertCSSColorToRgba(color)?.opacity ? color : "";
    }

    getComputedValues(el, styles) {
        const computedStyle = el.ownerDocument.defaultView.getComputedStyle(el);
        return Object.fromEntries(
            styles.map((style) => [style, computedStyle.getPropertyValue(style)])
        );
    }

    convertLength(el, value, saveUnit) {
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

    /**
     * [PROP] Custom → Primary / Secondary clears an inline value only where
     * the new type class changes the computed value compared with bare `.btn`;
     * a value the type leaves shared stays inline. The margin always goes.
     * With no `setClass`, every inline value goes.
     */
    clearCustomLook(el, setClass) {
        const styles = [...CUSTOM_COLOR_STYLES, ...CUSTOM_SIZE_STYLES].filter(
            (style) => style !== "border"
        );
        const inlineStyle = el.getAttribute("style");
        withoutTransition(el, () => {
            for (const style of ["border", ...styles]) {
                el.style.removeProperty(style);
            }
            const bare = this.getComputedValues(el, styles);
            setClass?.();
            const typed = setClass ? this.getComputedValues(el, styles) : {};
            if (inlineStyle === null) {
                el.removeAttribute("style");
            } else {
                el.setAttribute("style", inlineStyle);
            }
            const changed = styles.filter((style) => bare[style] !== typed[style]);
            for (const style of styles) {
                // [PROP] A shorthand's longhands go together: mass_mailing's
                // Primary changes only padding-x, yet its padding-y goes too.
                const group = SHORTHAND_GROUPS.find((longhands) => longhands.includes(style));
                if (
                    MARGIN_STYLES.includes(style) ||
                    (group || [style]).some((longhand) => changed.includes(longhand))
                ) {
                    el.style.removeProperty(style);
                }
            }
            this.getComputedValues(el, styles);
        });
        if (!el.getAttribute("style")) {
            el.removeAttribute("style");
        }
    }

    getValue({ editingElement, params }) {
        const classes = this.getClasses(editingElement);
        classes.shape ||= this.buttonConfig.defaultShape(editingElement);
        return classes[params.mainParam];
    }

    isApplied({ editingElement, params, value }) {
        return this.getValue({ editingElement, params }) === value;
    }
}

export class ButtonFillColorAction extends StyleAction {
    static id = "buttonFillColorAction";
    static dependencies = ["color"];

    getValue(context) {
        // This override is needed because when the button is in outline mode,
        // the color is not shown unless we hover the button
        const { editingElement: el } = context;
        return el.style.backgroundImage || el.style.backgroundColor || super.getValue(context);
    }
}

/**
 * [PROP] The Text color of an Outline Custom button is its border color
 * too, as on Bootstrap's Outline; a Fill button keeps its border.
 */
export class ButtonTextColorAction extends StyleAction {
    static id = "buttonTextColorAction";
    static dependencies = ["color"];

    apply(context) {
        super.apply(context);
        const { editingElement: el } = context;
        if (el.classList.contains("btn-outline-custom")) {
            // [PROP] The computed color, as a theme color is set as a class.
            setStyleWithoutTransition(
                el,
                "border-color",
                el.ownerDocument.defaultView.getComputedStyle(el).color
            );
        }
    }
}

registry.category("builder-plugins").add(ButtonStyleOptionPlugin.id, ButtonStyleOptionPlugin);
registry.category("builder-options").add(ButtonStyleOption.id, ButtonStyleOption);
