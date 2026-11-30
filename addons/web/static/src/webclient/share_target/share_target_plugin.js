import { Plugin, signal, useListener, usePlugin, useScope } from "@odoo/owl";
import { location } from "@web/core/browser/browser";
import { DialogPlugin } from "@web/core/dialog/dialog_plugin";
import { GlobalBusPlugin } from "@web/core/global_bus_plugin";
import { registry } from "@web/core/registry";
import { services } from "@web/core/services";
import { ShareTargetDialog } from "@web/webclient/share_target/share_target_dialog";

/**
 * Opens the share target dialog with the files shared to Odoo, either by the
 * operating system once the web client is ready, or by a component (`display`).
 */
export class ShareTargetPlugin extends Plugin {
    #dialog = usePlugin(DialogPlugin);
    #bus = usePlugin(GlobalBusPlugin).bus;

    hasShareTargetItems = registry.category("share_target_items").getAll().length > 0;

    /**
     * The function returning the files shared to the native mobile app when it
     * opens Odoo, set by web_mobile. Without it, the files come from the service
     * worker. Files dropped on the home menu are given to `display` directly.
     */
    sharedFilesProvider = signal(null);

    /**
     * What the Create button of the dialog does, set by the share target item it
     * displays (`useSaveHandler`).
     */
    #saveHandler = signal(null);

    // Resolved by the listener of the setup with the files the service worker sends
    #serviceWorkerFiles = Promise.withResolvers();

    setup() {
        if (this.hasShareTargetItems) {
            useListener(
                this.#bus,
                "WEB_CLIENT_READY",
                async () => {
                    const getFiles =
                        this.sharedFilesProvider() ?? (() => this.getServiceWorkerFiles());
                    this.display(await getFiles());
                },
                { once: true }
            );
        }
        if (navigator.serviceWorker) {
            useListener(navigator.serviceWorker, "message", (event) => {
                if (event.data.action === "odoo_share_target_ack") {
                    this.#serviceWorkerFiles.resolve(event.data.shared_files);
                }
            });
        }
    }

    /**
     * @returns {Promise<File[]>}
     */
    getServiceWorkerFiles() {
        const controller = navigator.serviceWorker?.controller;
        if (!controller || new URL(location).searchParams.get("share_target") !== "trigger") {
            return Promise.resolve([]);
        }
        controller.postMessage("odoo_share_target");
        return this.#serviceWorkerFiles.promise;
    }

    /**
     * @param {File[] | FileList} files
     */
    display(files) {
        if (files?.length) {
            this.#dialog.add(ShareTargetDialog, {
                files: Array.from(files),
                save: () => this.#saveHandler()?.(),
            });
        }
    }

    /**
     * Makes `handler` what the Create button does, as long as the calling
     * component lives.
     *
     * @param {() => Promise<void>} handler
     */
    useSaveHandler(handler) {
        this.#saveHandler.set(handler);
        useScope().onDestroy(() => {
            // While the user switches items, the new one sets its handler before the
            // old one is destroyed: the old one must not clear it
            if (this.#saveHandler() === handler) {
                this.#saveHandler.set(null);
            }
        });
    }
}

services.add(ShareTargetPlugin);
