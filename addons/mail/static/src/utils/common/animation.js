import { useOnChange } from "@odoo/owl";

const DEFAULT_OPTIONS = { duration: 200, easing: "cubic-bezier(.2, 0, 0, 1)" };

/** Whether to animate: not for users who asked for less motion. */
export function canAnimate() {
    return !matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Plays a short animation on `el`, over its final state: nothing has to wait for it.
 *
 * @param {HTMLElement|null|undefined} el
 * @param {Keyframe[]} keyframes
 * @param {KeyframeAnimationOptions} [options]
 * @returns {Animation|undefined}
 */
export function animate(el, keyframes, options) {
    if (el && canAnimate()) {
        return el.animate(keyframes, { ...DEFAULT_OPTIONS, ...options });
    }
}

/**
 * Makes an element go smoothly to the height of its new content.
 *
 * @param {() => HTMLElement|null} ref
 */
export function useSmoothHeight(ref) {
    // not `offsetHeight`, rounded: the end of the animation would jump
    const getHeight = (el) => el.getBoundingClientRect().height;
    /** @type {number} */
    let height;
    /** @type {Animation|undefined} */
    let animation;
    // not a resize observer: it is too late there to give back the previous height
    const observer = new MutationObserver(() => {
        const el = ref();
        if (!el) {
            return;
        }
        const isRunning = animation?.playState === "running";
        const from = isRunning ? getHeight(el) : height;
        // content that appears where there was none fades in
        const opacity = isRunning ? getComputedStyle(el).opacity : Number(from > 0);
        animation?.cancel();
        height = getHeight(el);
        if (from !== height) {
            animation = animate(
                el,
                [
                    { height: `${from}px`, opacity, overflowY: "hidden" },
                    { height: `${height}px`, opacity: 1, overflowY: "hidden" },
                ],
                { duration: 200, easing: "ease-in-out" }
            );
        }
    });
    // other changes of height, e.g. when the text wraps again after a resize
    const resizeObserver = new ResizeObserver(([{ target }]) => {
        if (animation?.playState !== "running") {
            height = getHeight(target);
        }
    });
    useOnChange(
        () => [ref()],
        (el) => {
            if (el) {
                height = getHeight(el);
                observer.observe(el, { childList: true, characterData: true, subtree: true });
                resizeObserver.observe(el);
                return () => {
                    observer.disconnect();
                    resizeObserver.disconnect();
                };
            }
        }
    );
}
