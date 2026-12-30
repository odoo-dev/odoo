import { onPatched, useListener } from "@odoo/owl";
import { getActiveHotkey } from "@web/core/hotkeys/hotkey_utils";
import { localization } from "@web/core/l10n/localization";

/**
 * Keyboard counterpart of `useSortable` and `useNestedSortable`: the arrow keys,
 * pressed on the handle of an item, call the same `onDrop` as a drag and drop.
 * Up and down move the item among its siblings, left and right (mirrored in
 * RTL) un-nest and nest it. The handle is focused back once the move is
 * rendered, so the list must be rendered by the component using this hook.
 *
 * @param {Object} params
 * @param {import("@odoo/owl").Signal<HTMLElement | null>} params.ref root
 *      element of the list
 * @param {string} params.elements selector of the items
 * @param {string} params.handle selector of the handle, inside an item
 * @param {(params: Object) => void} params.onDrop receives the `element`,
 *      `previous`, `next` and `parent` elements
 * @param {(element: HTMLElement, direction: -1|1) => string|undefined} [params.changeNesting]
 *      nests (1) or un-nests (-1) the item, and returns its selector if it moved
 */
export function useKeyboardReorder({ ref, elements, handle, onDrop, changeNesting }) {
    let getMovedEl = null;

    onPatched(() => {
        getMovedEl?.()?.querySelector(handle).focus();
        getMovedEl = null;
    });

    function move(element, direction) {
        const listEl = element.parentElement;
        const getItemEls = () => [...listEl.children].filter((el) => el.matches(elements));
        const itemEls = getItemEls();
        const newIndex = itemEls.indexOf(element) + direction;
        if (!itemEls[newIndex]) {
            return;
        }
        const siblingEls = itemEls.filter((el) => el !== element);
        getMovedEl = () => getItemEls()[newIndex];
        onDrop({
            element,
            previous: siblingEls[newIndex - 1] || null,
            next: siblingEls[newIndex] || null,
            parent: listEl.closest(elements),
        });
    }

    function nest(element, direction) {
        const selector = changeNesting(element, direction);
        if (selector) {
            getMovedEl = () => ref().querySelector(selector);
        }
    }

    useListener(ref, "keydown", (ev) => {
        const element = ev.target.closest(handle)?.closest(elements);
        if (!element) {
            return;
        }
        const nestDirection = localization.direction === "rtl" ? -1 : 1;
        const handler = {
            arrowup: () => move(element, -1),
            arrowdown: () => move(element, 1),
            ...(changeNesting && {
                arrowleft: () => nest(element, -nestDirection),
                arrowright: () => nest(element, nestDirection),
            }),
        }[getActiveHotkey(ev)];
        if (handler) {
            ev.preventDefault();
            // Ignore the key while the previous move is not rendered yet.
            if (!getMovedEl) {
                handler();
            }
        }
    });
}
