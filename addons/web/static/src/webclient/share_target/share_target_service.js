import { registry } from "@web/core/registry";
import { location, browser } from "@web/core/browser/browser";
import { ShareTargetDialog } from "@web/webclient/share_target/share_target_dialog";

export const shareTargetService = {
    dependencies: ["dialog"],
    /**
     * @return {Promise<File[]>}
     */
    async _getShareTargetFiles() {
        return new Promise((resolve) => {
            if (
                !(
                    browser.navigator.serviceWorker?.controller &&
                    new URL(location).searchParams.get("share_target") === "trigger"
                )
            ) {
                return resolve([]);
            }
            const onmessage = (event) => {
                if (event.data.action === "odoo_share_target_ack") {
                    resolve(event.data.shared_files);
                    browser.navigator.serviceWorker.removeEventListener("message", onmessage);
                }
            };
            browser.navigator.serviceWorker.addEventListener("message", onmessage);
            browser.navigator.serviceWorker.controller.postMessage("odoo_share_target");
        });
    },

    _displayShareTarget(files, { dialog }) {
        if (files?.length) {
            dialog.add(ShareTargetDialog, {
                files: Array.from(files),
                close: () => {},
            });
        }
    },

    start(env, services) {
        /** @type {Record<string, () => void>} */
        const hooks = {};
        const shareTargetItems = registry.category("share_target_items").getAll();
        const api = {
            /** Whether at least one item is available, known once `ready` resolves. */
            hasShareTargetItems: false,
            /** The available items, sorted by sequence, known once `ready` resolves. */
            items: [],
            ready: Promise.allSettled(shareTargetItems.map((item) => item.isAvailable())).then(
                (results) => {
                    api.items = shareTargetItems
                        .filter((_, i) => results[i].status === "fulfilled" && results[i].value)
                        .sort((itemA, itemB) => itemA.sequence - itemB.sequence);
                    api.hasShareTargetItems = api.items.length > 0;
                }
            ),
            display: (files) => {
                if (api.hasShareTargetItems) {
                    shareTargetService._displayShareTarget(files, services);
                }
            },
            setHook(name, fn) {
                hooks[name] = fn;
                return () => {
                    if (hooks[name] !== fn) {
                        return;
                    }
                    delete hooks[name];
                };
            },
            callHook(name) {
                return hooks[name]?.();
            },
        };
        if (shareTargetItems.length) {
            env.bus.addEventListener(
                "WEB_CLIENT_READY",
                async () => {
                    await api.ready;
                    if (!api.hasShareTargetItems) {
                        return;
                    }
                    const files = await shareTargetService._getShareTargetFiles();
                    api.display(files);
                },
                { once: true }
            );
        }
        return api;
    },
};

registry.category("services").add("share_target", shareTargetService);
