import { Plugin } from "@odoo/owl";
import { services } from "@web/core/services";

export class WebsiteMenusPlugin extends Plugin {
    updateCallbacks = new Set();

    registerCallback(fn) {
        this.updateCallbacks.add(fn);
        return () => this.updateCallbacks.delete(fn);
    }

    triggerCallbacks() {
        for (const callback of this.updateCallbacks) {
            callback();
        }
    }
}

services.add(WebsiteMenusPlugin);
