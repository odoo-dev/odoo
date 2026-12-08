import { StyleAction, withoutTransition } from "@html_builder/core/core_builder_action_plugin";
import { isOutline } from "@html_editor/utils/button_style";
import { getContrastingColor } from "@web/core/utils/colors";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { HOVER_COLOR } from "./custom_button_look";
import { getComputedValues, PADDING_STYLES, setStyleWithoutTransition } from "./utils";

/** [PROP] Sets one inline style of a button. */
export class ButtonInlineStyleAction extends StyleAction {
    static id = "buttonInlineStyle";
}

/**
 * [PROP] Sets one value per axis of a button: the param (e.g. `padding-y`)
 * sets each style of `SIDES[param]` (e.g. top and bottom); it reads the first.
 * Subclasses set `SIDES` and an id.
 */
export class ButtonAxisStyleAction extends ButtonInlineStyleAction {
    /** @type {Object<string, string[]>} */
    static SIDES = {};

    getValue({ editingElement, params }) {
        const [side] = this.constructor.SIDES[params.mainParam];
        return withoutTransition(editingElement, () =>
            getComputedStyle(editingElement).getPropertyValue(side)
        );
    }
    apply({ editingElement, params, value }) {
        for (const side of this.constructor.SIDES[params.mainParam]) {
            editingElement.style.setProperty(side, value);
        }
    }
}

/** [PROP] Sets each side of a button's padding: padding-y sets top and bottom. */
export class ButtonPaddingAction extends ButtonAxisStyleAction {
    static id = "buttonPadding";
    static SIDES = PADDING_STYLES;
}

/**
 * [PROP] Sets a button's font size through its CustomButtonLook (subclasses
 * may write another size, e.g. a responsive one).
 */
export class ButtonFontSizeAction extends ButtonInlineStyleAction {
    static id = "buttonFontSize";
    static dependencies = [...ButtonInlineStyleAction.dependencies, "buttonStyleOption"];

    getLook(el) {
        return this.dependencies.buttonStyleOption.getLook(el);
    }
    getValue({ editingElement, params }) {
        const inlineValue = editingElement.style.getPropertyValue(params.mainParam);
        // [PROP] `super` (StyleAction) reads the computed value.
        return (
            this.getLook(editingElement).readFontSize(inlineValue) || super.getValue(...arguments)
        );
    }
    apply({ editingElement, params, value }) {
        const fontSize = this.getLook(editingElement).writtenFontSize(value);
        if (fontSize && fontSize !== value) {
            // [PROP] Not `setStyle` (`super`, StyleAction): it splits a value on
            // its spaces.
            setStyleWithoutTransition(editingElement, params.mainParam, fontSize);
            return;
        }
        return super.apply(...arguments);
    }
}

/**
 * [PROP] Sets a Custom button's fill; reads the inline fill first, as an
 * Outline button shows it only on hover.
 */
export class ButtonFillColorAction extends StyleAction {
    static id = "buttonFillColorAction";
    static dependencies = ["color"];

    getValue(context) {
        // This override is needed because when the button is in outline mode,
        // the color is not shown unless we hover the button
        const { editingElement: el } = context;
        return el.style.backgroundImage || el.style.backgroundColor || super.getValue(context);
    }

    /** [PROP] An Outline button's hover text follows its new fill. */
    apply(context) {
        super.apply(context);
        const { editingElement: el } = context;
        if (!isOutline(el)) {
            return;
        }
        const paletteFill = [...el.classList].find((cls) => /^bg-(o-color-\d|\d{3})$/.test(cls));
        const fill =
            el.style.backgroundColor ||
            (paletteFill &&
                getCSSVariableValue(paletteFill.slice(3), getHtmlStyle(el.ownerDocument)));
        if (fill) {
            el.style.setProperty(HOVER_COLOR, getContrastingColor(fill));
        } else {
            el.style.removeProperty(HOVER_COLOR);
        }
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
        if (isOutline(el)) {
            // [PROP] The computed color, as a palette color is set as a class.
            setStyleWithoutTransition(el, "border-color", getComputedValues(el, ["color"]).color);
        }
    }
}
