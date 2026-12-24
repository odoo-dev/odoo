// Utilities for managing the number of elements per row in dynamic carousel
// snippets.
export const DYNAMIC_SNIPPET_DEFAULT_ITEMS_PER_ROW_LEFT_TITLE = 2;
export const DYNAMIC_SNIPPET_DEFAULT_ITEMS_PER_ROW = 4;
export const DYNAMIC_SNIPPET_DEFAULT_ITEMS_PER_ROW_SM = 1;

export function updateDynamicCarouselNumberOfElements(editingElement) {
    const dynamicCarouselEl = editingElement.closest(".o_dynamic_carousel_snippet");
    if (!dynamicCarouselEl) {
        return;
    }
    const hasTitleAside = !!dynamicCarouselEl.querySelector(".s_dynamic_snippet_title_aside");
    const isContainerFluid = !!dynamicCarouselEl.querySelector(".container-fluid");

    dynamicCarouselEl.dataset.numberOfElements =
        hasTitleAside && !isContainerFluid
            ? DYNAMIC_SNIPPET_DEFAULT_ITEMS_PER_ROW_LEFT_TITLE
            : DYNAMIC_SNIPPET_DEFAULT_ITEMS_PER_ROW;
}

// The card repeated for each record of a dynamic snippet. Nested cards and the
// single record layout (`s_card`) are left out.
export const DYNAMIC_SNIPPET_CARD_SELECTOR =
    ".dynamic_snippet_template .card:not(.s_card, .dynamic_snippet_template .card .card)";

const CARD_CLASS_REGEX =
    /^(o_cc\d+|bg-.+|shadow(-.+)?|o-shadow-custom|border(-.+)?|rounded(-.+)?)$/;
const CARD_STYLE_REGEX = /^(background|border|--box-border|box-shadow)/;

const isThemeColorClass = (name) => /^(o_cc\d+|bg-.+)$/.test(name);
const hasBackgroundStyle = (style) =>
    Object.keys(style).some((property) => property.startsWith("background"));

/**
 * Resets a dynamic snippet card to its template, then applies the given style.
 *
 * @param {HTMLElement} cardEl
 * @param {string} [cardStyle] value of the snippet's `data-card-style`
 */
export function applyDynamicSnippetCardStyle(cardEl, cardStyle) {
    // Kept on the node because the builder and the page interactions run in
    // different windows. Never saved: cards are removed before saving.
    cardEl.dataset.cardTemplateClass ??= cardEl.className;
    cardEl.dataset.cardTemplateStyle ??= cardEl.getAttribute("style") || "";

    cardEl.className = cardEl.dataset.cardTemplateClass;
    if (cardEl.dataset.cardTemplateStyle) {
        cardEl.setAttribute("style", cardEl.dataset.cardTemplateStyle);
    } else {
        cardEl.removeAttribute("style");
    }
    if (cardEl.dataset.cardAddedVxml) {
        delete cardEl.dataset.vxml;
        delete cardEl.dataset.cardAddedVxml;
    }
    delete cardEl.dataset.cardImpliedPreset;
    delete cardEl.dataset.oeShapeData;
    // The end of a preview can leave a second shape.
    for (const shapeEl of cardEl.querySelectorAll(":scope > .o_we_shape")) {
        shapeEl.remove();
    }
    if (!cardStyle) {
        return;
    }

    const { add = [], remove = [], style = {}, shape } = JSON.parse(cardStyle);
    if (add.some((name) => /^(shadow(-.+)?|o-shadow-custom)$/.test(name))) {
        cardEl.classList.remove("shadow", "shadow-sm", "shadow-lg");
    }
    // shortcut: removing a class is lost if a generic snippet is edited after
    // switching to a model whose card lacks that class, store the style per
    // template if that matters.
    cardEl.classList.remove(...remove);
    cardEl.classList.add(...add);
    const hasThemeColor = add.some(isThemeColorClass);
    if (hasThemeColor) {
        cardEl.classList.add("o_cc");
        // It would keep the card from using the text color of the preset.
        cardEl.classList.remove("text-reset");
    }
    if (hasThemeColor || hasBackgroundStyle(style) || shape) {
        // Without a version, the card body has a white layer and a dark text.
        if (!cardEl.hasAttribute("data-vxml")) {
            cardEl.dataset.vxml = "001";
            cardEl.dataset.cardAddedVxml = "true";
        }
        if (![...cardEl.classList].some(isThemeColorClass)) {
            // Same preset as a Card block just dropped. The mark tells it apart
            // from a preset chosen by the user.
            cardEl.classList.add("o_cc", "o_cc1");
            cardEl.classList.remove("text-reset");
            cardEl.dataset.cardImpliedPreset = hasBackgroundStyle(style) ? "background" : "shape";
        }
    }
    for (const [property, value] of Object.entries(style)) {
        cardEl.style.cssText += `; ${property}: ${value}`;
    }
    if (shape) {
        cardEl.dataset.oeShapeData = JSON.stringify(shape.data);
        cardEl.style.position = "relative";
        const shapeEl = cardEl.ownerDocument.createElement("div");
        shapeEl.className = shape.class;
        shapeEl.style.cssText = shape.style;
        cardEl.prepend(shapeEl);
    }
}

/**
 * Reads how a dynamic snippet card differs from its template.
 *
 * @param {HTMLElement} cardEl card already handled by
 *     `applyDynamicSnippetCardStyle`
 * @returns {string} value for the snippet's `data-card-style`, "" if the card
 *     is the same as its template
 */
export function getDynamicSnippetCardStyle(cardEl) {
    const templateEl = document.createElement("div");
    templateEl.className = cardEl.dataset.cardTemplateClass;
    templateEl.style.cssText = cardEl.dataset.cardTemplateStyle;

    const getMissingClasses = (el, otherEl) =>
        [...el.classList]
            .filter((name) => CARD_CLASS_REGEX.test(name) && !otherEl.classList.contains(name))
            .sort();
    let add = getMissingClasses(cardEl, templateEl);
    const remove = getMissingClasses(templateEl, cardEl);

    const getStyleValue = (el, property) => {
        const priority = el.style.getPropertyPriority(property);
        return el.style.getPropertyValue(property) + (priority && ` !${priority}`);
    };
    // shortcut: an inline style set by the template itself cannot be removed,
    // store removed properties if a card template ever has one.
    const style = {};
    for (const property of [...cardEl.style].sort()) {
        const value = getStyleValue(cardEl, property);
        if (CARD_STYLE_REGEX.test(property) && value !== getStyleValue(templateEl, property)) {
            style[property] = value;
        }
    }

    // Once the implying color is gone, a remaining preset 1 was picked by the
    // user.
    // shortcut: preset 1 is not stored when picked on a card with only a shape,
    // or after a custom color if the preset has a gradient (only the gradient
    // is), mark the user's choice in the color action if that matters.
    const { cardImpliedPreset } = cardEl.dataset;
    if (
        cardImpliedPreset === "shape" ||
        (cardImpliedPreset === "background" &&
            (hasBackgroundStyle(style) || add.some((name) => name.startsWith("bg-"))))
    ) {
        add = add.filter((name) => name !== "o_cc1");
    }

    const cardStyle = {};
    if (add.length) {
        cardStyle.add = add;
    }
    if (remove.length) {
        cardStyle.remove = remove;
    }
    if (Object.keys(style).length) {
        cardStyle.style = style;
    }
    const shapeEl = cardEl.querySelector(":scope > .o_we_shape");
    if (shapeEl && cardEl.dataset.oeShapeData) {
        // `ZoomedBackgroundShape` adds an offset depending on the screen.
        const shapeStyle = shapeEl.cloneNode().style;
        shapeStyle.removeProperty("left");
        shapeStyle.removeProperty("right");
        cardStyle.shape = {
            data: JSON.parse(cardEl.dataset.oeShapeData),
            class: shapeEl.className,
            style: shapeStyle.cssText,
        };
    }
    return Object.keys(cardStyle).length ? JSON.stringify(cardStyle) : "";
}
