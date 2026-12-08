import { _t } from "@web/core/l10n/translation";

/**
 * Return the default color options for the editor.
 *
 * Each option is an object with:
 *  - type      : identifier of the role (e.g., "link", "primary").
 *  - label     : UI label shown in the editor.
 *  - className : optional CSS classes for preview elements.
 *  - style     : optional inline style for preview elements.
 */
export const BUTTON_TYPES = [
    {
        type: "link",
        label: _t("Link"),
        style: "color: #008f8c;",
    },
    {
        type: "primary",
        label: _t("Button Primary"),
        className: "btn btn-sm btn-primary",
    },
    {
        type: "secondary",
        label: _t("Button Secondary"),
        className: "btn btn-sm btn-secondary",
    },
    {
        type: "custom",
        label: _t("Custom"),
    },
    // Note: by compatibility the dialog should be able to remove old
    // colors that were suggested like the BS status colors or the
    // alpha -> epsilon classes. This is currently done by removing
    // all btn-* classes anyway.
];

/** [PROP] The Style a button with no style class shows. */
export const DEFAULT_BUTTON_SHAPE = "fill";

export const BUTTON_SHAPES = [
    { shape: "fill", label: _t("Fill") },
    { shape: "outline", label: _t("Outline") },
];

export const BUTTON_SIZES = [
    { size: "sm", label: _t("Small") },
    { size: "", label: _t("Medium") },
    { size: "lg", label: _t("Large") },
];

/** [PROP] A palette color class of a button's text or fill. */
export const PALETTE_CLASS = /^(text|bg)-(o-color-\d|\d{3})$/;

export function computeButtonClasses(el, { type, size, shape }) {
    // [PROP] A legacy `rounded-pill` / `rounded-circle` / `flat` class stays
    // as it is: no shape sets them anymore.
    const classes = [...el.classList].filter(
        (value) => !value.startsWith("btn") && !PALETTE_CLASS.test(value)
    );

    if (!type || type === "link") {
        return classes.filter(Boolean).join(" ");
    }

    classes.push("btn");
    if (size) {
        classes.push(`btn-${size}`);
    }

    classes.push(shape ? `btn-${shape}-${type}` : `btn-${type}`);

    return classes.filter(Boolean).join(" ");
}

export function getButtonType(el) {
    if (el.classList.contains("btn")) {
        const match = el.className.match(/btn(-[a-z0-9_-]*)(primary|secondary|custom)/);
        return match?.pop() || "link";
    }
    return "link";
}

export function getButtonSize(el) {
    return el.className.match(/btn-(sm|lg)/)?.[1] || "";
}

export function getButtonShape(el) {
    return el.className.match(/\bbtn-(fill|outline)-/)?.[1] || "";
}

/** [PROP] Whether the Custom button `el` is Outline. */
export function isOutline(el) {
    return getButtonShape(el) === "outline";
}
