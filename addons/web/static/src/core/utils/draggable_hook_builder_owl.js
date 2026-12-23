import { onWillUnmount, proxy, useListener, useOnChange } from "@odoo/owl";
import { makeDraggableHook as nativeMakeDraggableHook } from "./draggable_hook_builder";
import { useThrottleForAnimation } from "./timing";

/**
 * Set of default `makeDraggableHook` setup hooks that makes use of Owl lifecycle
 * and reactivity hooks to properly set up, update and tear down the elements and
 * listeners added by the draggable hook builder.
 *
 * @see {nativeMakeDraggableHook}
 * @type {typeof nativeMakeDraggableHook}
 */
export function makeDraggableHook(hookParams) {
    return (params) =>
        nativeMakeDraggableHook({
            ...hookParams,
            setupHooks: {
                addListener: useListener,
                // `setup` runs before the component is in the DOM, so `params.ref()` is
                // still empty at that point and there is nothing to make draggable yet.
                // Reading the ref in the dependencies makes `useOnChange` run again when
                // the element is mounted, and later if the element or a param changes.
                // The ref must be read here because the draggable hook builder reads it
                // with `untrack`, which means that it is not notified of its changes.
                setup: (effect, computeDependencies) =>
                    useOnChange(
                        () => (params.ref() ? [params.ref(), ...computeDependencies()] : []),
                        (el, ...dependencies) => el && effect(...dependencies)
                    ),
                teardown: onWillUnmount,
                throttle: useThrottleForAnimation,
                wrapState: proxy,
            },
        })(params);
}
