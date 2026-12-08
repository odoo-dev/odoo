import { BuilderAction } from "@html_builder/core/builder_action";
import {
    computeButtonClasses,
    getButtonShape,
    getButtonSize,
    getButtonType,
} from "@html_editor/utils/button_style";

/**
 * [PROP] Sets one class of a button: its type, size or shape (`static mode`).
 * A Custom button's inline look follows (CustomButtonLook).
 */
export class ButtonClassAction extends BuilderAction {
    static dependencies = ["buttonStyleOption"];
    /** @type {"type"|"size"|"shape"} */
    static mode;

    get buttonConfig() {
        return this.dependencies.buttonStyleOption.getConfig();
    }

    getLook(el) {
        return this.dependencies.buttonStyleOption.getLook(el);
    }

    /** The type, size and shape class names of `el`; no shape is "". */
    getClasses(el) {
        return { type: getButtonType(el), size: getButtonSize(el), shape: getButtonShape(el) };
    }

    /** The classes of `el` once its `mode` is `value`. */
    getNewClasses(el, value) {
        return { ...this.getClasses(el), [this.constructor.mode]: value };
    }

    setClass(el, value) {
        el.className = computeButtonClasses(el, this.getNewClasses(el, value));
    }

    apply({ editingElement: el, value }) {
        const setClass = () => this.setClass(el, value);
        if (getButtonType(el) === "custom") {
            this.getLook(el).followClassChange(setClass);
        } else {
            setClass();
        }
    }

    getValue({ editingElement }) {
        return this.getClasses(editingElement)[this.constructor.mode];
    }

    isApplied({ editingElement, value }) {
        return this.getValue({ editingElement }) === value;
    }
}

/** [PROP] Sets the type class of a button (the Type select). */
export class ButtonTypeAction extends ButtonClassAction {
    static id = "buttonTypeAction";
    static mode = "type";

    getNewClasses(el, value) {
        const classes = super.getNewClasses(el, value);
        if (value === "custom" && !classes.shape) {
            // [PROP] A bare button keeps its default Style as a class. Fill is
            // Custom's default Style, so it stays bare (`btn-custom`).
            classes.shape = this.buttonConfig.defaultShape(el) === "outline" ? "outline" : "";
        }
        return classes;
    }

    /**
     * [PROP] Custom copies the type's look inline; any other type clears the
     * whole inline look. Custom on a Custom button changes nothing.
     */
    apply({ editingElement: el, value }) {
        const look = this.getLook(el);
        const setClass = () => this.setClass(el, value);
        if (value === "custom") {
            if (getButtonType(el) !== "custom") {
                look.copyTypeLook(setClass);
            }
            return;
        }
        look.clearAll();
        setClass();
    }
}

/** [PROP] Sets the size class of a button (the Size select). */
export class ButtonSizeAction extends ButtonClassAction {
    static id = "buttonSizeAction";
    static mode = "size";
}

/** [PROP] Picking the default Style (`defaultShape`) removes the class. */
export class ButtonShapeAction extends ButtonClassAction {
    static id = "buttonShapeAction";
    static mode = "shape";

    getNewClasses(el, value) {
        const classes = super.getNewClasses(el, value);
        if (value === this.buttonConfig.defaultShape(el)) {
            classes.shape = "";
        }
        return classes;
    }

    getValue({ editingElement }) {
        return super.getValue({ editingElement }) || this.buttonConfig.defaultShape(editingElement);
    }

    /**
     * [PROP] The button's own Style class, "" if none (ButtonShapeSelect's ×).
     * A Custom button has no default Style to reset to: "" too.
     */
    getOwnShape(el) {
        return getButtonType(el) === "custom" ? "" : getButtonShape(el);
    }
}
