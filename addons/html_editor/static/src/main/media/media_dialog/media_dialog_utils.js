import { ImageSelector } from "./image_selector";
import { IconSelector } from "./icon_selector";
import { _t } from "@web/core/l10n/translation";

export const TABS = {
    IMAGES: {
        id: "IMAGES",
        title: _t("Images"),
        Component: ImageSelector,
        sequence: 10,
    },
    ICONS: {
        id: "ICONS",
        title: _t("Icons"),
        Component: IconSelector,
        sequence: 20,
    },
};

/**
 * Give a media chosen to replace another one the classes and style of the
 * replaced media, without those specific to the other kinds of media, then its
 * own kind's classes.
 *
 * @param {HTMLElement} element the chosen media
 * @param {Object} params
 * @param {HTMLElement} [params.oldMediaNode] the replaced media
 * @param {Object} params.Component the selector of the chosen media's kind
 *      (`mediaSpecificClasses`, `mediaSpecificStyles`, `mediaExtraClasses`)
 * @param {Object[]} params.otherComponents the selectors of the other kinds
 * @param {Array<String>} [params.extraClassesToAdd]
 * @param {Array<String>} [params.extraClassesToRemove]
 */
export function applyMediaClasses(
    element,
    { oldMediaNode, Component, otherComponents, extraClassesToAdd = [], extraClassesToRemove = [] }
) {
    if (oldMediaNode) {
        const oldMediaClasses = [...oldMediaNode.classList].filter(
            // If we replace an existing icon from the media dialog, we
            // don't want to keep the filled state if the new icon is not
            // filled. We also want to remove FA classes in case we replace
            // a legacy FA icon.
            (cls) =>
                !["oi-filled", "fab", "fad", "far", "fa"].includes(cls) && !cls.startsWith("fa-")
        );
        element.classList.add(...oldMediaClasses);
        const style = oldMediaNode.getAttribute("style");
        if (style) {
            element.setAttribute("style", style);
        }
    }
    for (const OtherComponent of otherComponents) {
        for (const property of OtherComponent.mediaSpecificStyles) {
            // Remove styles that do not also exist in the target type.
            if (!Component.mediaSpecificStyles.includes(property)) {
                element.style.removeProperty(property);
            }
        }
        element.classList.remove(...OtherComponent.mediaSpecificClasses);
        const otherExtraClasses = [];
        for (const name of OtherComponent.mediaExtraClasses) {
            if (typeof name === "string") {
                otherExtraClasses.push(name);
            } else {
                // Regex
                for (const className of element.classList) {
                    if (className.match(name)) {
                        otherExtraClasses.push(className);
                    }
                }
            }
        }
        // Remove classes that do not also exist in the target type.
        element.classList.remove(
            ...otherExtraClasses.filter((candidateName) => {
                for (const name of Component.mediaExtraClasses) {
                    if (typeof name === "string") {
                        if (candidateName === name) {
                            return false;
                        }
                    } else {
                        // Regex
                        if (candidateName.match(name)) {
                            return false;
                        }
                    }
                }
                return true;
            })
        );
    }

    element.classList.add(...extraClassesToAdd);

    element.classList.remove(...extraClassesToRemove);
    element.classList.remove("o_modified_image_to_save");
    element.classList.remove("oe_edited_link");
    element.classList.add(...Component.mediaSpecificClasses);
}

/**
 * Render the selected media for insertion in the editor
 *
 * @param orm
 * @param {String} activeTab
 * @param {Object} availableTabs
 * @param {HTMLElement} oldMediaNode
 * @param {Array<Object>} selectedMedia
 * @param {Array<String>} extraClassesToAdd
 * @returns {Array<HTMLElement>}
 */
export async function renderMedia({
    orm,
    activeTab,
    availableTabs,
    document,
    oldMediaNode,
    selectedMedia,
    extraClassesToAdd,
    extraClassesToRemove,
}) {
    const activeTabComponent = availableTabs[activeTab].Component;
    const elements = await activeTabComponent.createElements(selectedMedia, { orm: orm, document });
    const otherComponents = Object.keys(availableTabs)
        .filter((key) => key !== activeTab)
        .map((key) => availableTabs[key].Component);
    for (const element of elements) {
        applyMediaClasses(element, {
            oldMediaNode,
            Component: activeTabComponent,
            otherComponents,
            extraClassesToAdd,
            extraClassesToRemove,
        });
    }
    return elements;
}
