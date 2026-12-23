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
