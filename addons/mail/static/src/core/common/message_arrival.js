import { animate, canAnimate } from "@mail/utils/common/animation";
import { onMounted, onPatched, onWillPatch } from "@odoo/owl";

/** Short, as it plays for each message. */
const SLIDE_OPTIONS = { duration: 120 };

/**
 * Animates a sent message added at the end of a thread, when this end is visible:
 * the thread slides up to make room.
 *
 * @param {Object} params
 * @param {() => import("models").Message[]} params.messages in their display order.
 * @param {() => import("models").Thread} params.thread
 * @param {(message: import("models").Message) => HTMLElement|undefined} params.getMessageEl
 * @param {() => HTMLElement|null} params.threadRef
 * @param {() => boolean} params.isAtEnd
 */
export function useMessageArrival({ messages, thread, getMessageEl, threadRef, isAtEnd }) {
    /** Last message at the last render, and its thread. */
    let last;
    /** Position of the element of this message before the patch. */
    let lastTop;
    const saveLast = () => {
        const message = messages().at(-1);
        last = message && { key: message.renderKey, thread: thread(), el: getMessageEl(message) };
    };
    onMounted(saveLast);
    onWillPatch(() => {
        lastTop =
            last?.el?.isConnected && messages().at(-1)?.renderKey !== last.key && isAtEnd()
                ? last.el.getBoundingClientRect().top
                : undefined;
    });
    onPatched(() => {
        const previous = last;
        saveLast();
        if (
            lastTop === undefined ||
            !last?.el ||
            previous.thread !== last.thread ||
            messages().at(-2)?.renderKey !== previous.key ||
            !isAtEnd() ||
            !canAnimate()
        ) {
            return;
        }
        const message = messages().at(-1);
        if (!message.isPending && !message.temporaryId) {
            return;
        }
        const distance = lastTop - previous.el.getBoundingClientRect().top;
        if (distance > 0) {
            slideContent(last.el.parentElement, distance);
        }
    });

    /**
     * Slides each visible element rather than the content as a whole, clipped so
     * that the scroll height does not change.
     *
     * @param {HTMLElement} contentEl
     * @param {number} distance
     */
    function slideContent(contentEl, distance) {
        const { top } = threadRef().getBoundingClientRect();
        // all measured first, as a change of style in between is slow
        const visibleEls = [];
        for (let el = contentEl.lastElementChild; el; el = el.previousElementSibling) {
            if (el.getBoundingClientRect().bottom + distance < top) {
                break;
            }
            visibleEls.push(el);
        }
        for (const el of visibleEls) {
            animate(
                el,
                [{ transform: `translateY(${distance}px)` }, { transform: "none" }],
                SLIDE_OPTIONS
            );
        }
        animate(contentEl, [{ overflowY: "clip" }, { overflowY: "clip" }], SLIDE_OPTIONS);
    }
}
