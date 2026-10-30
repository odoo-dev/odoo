import { Plugin } from "@html_editor/plugin";
import { markup, usePlugin } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";

export class SaveSnippetPlugin extends Plugin {
    static id = "mass_mailing.SaveSnippetPlugin";
    notification = usePlugin(NotificationPlugin);
    resources = {
        custom_snippets_notification_overrides: this.handleCustomSnippetNotification.bind(this),
        clean_for_save_processors: (rootEl, { saveSnippet } = {}) => {
            if (saveSnippet) {
                const dynamicPlaceholders = rootEl.querySelectorAll("t[t-out]");
                dynamicPlaceholders.forEach((placeholderEl) => {
                    const placeholderString =
                        placeholderEl.innerText || placeholderEl.getAttribute("t-out");
                    placeholderEl.before(placeholderString);
                    placeholderEl.remove();
                });
            }
            return rootEl;
        },
    };

    handleCustomSnippetNotification(savedName) {
        if (this.config.getRecordInfo().resModel !== "mailing.mailing") {
            return false;
        }
        const message = _t(
            "Your custom snippet was successfully saved as %s. Find it in your custom snippets collection.",
            markup`<strong>${savedName}</strong>`
        );
        this.closeNotification = this.notification.add(message, {
            type: "success",
            autocloseDelay: 10000,
        });
        return true;
    }
}
registry.category("mass_mailing-builder-plugins").add(SaveSnippetPlugin.id, SaveSnippetPlugin);
