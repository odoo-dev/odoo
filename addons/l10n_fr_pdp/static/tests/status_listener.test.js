import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { expect, test } from "@odoo/hoot";
import {
    destroyApp,
    getService,
    makeTestApp,
    mountView,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";

defineMailModels();

test("bus subscription is removed when the KYC status form is destroyed", async () => {
    await makeTestApp();
    const subscriptions = [];
    patchWithCleanup(getService("bus_service"), {
        subscribe(type, callback) {
            if (type === "auth_done") {
                subscriptions.push(type);
            }
            return super.subscribe(type, callback);
        },
        unsubscribe(type, callback) {
            if (type === "auth_done") {
                subscriptions.pop();
            }
            return super.unsubscribe(type, callback);
        },
    });
    await mountView({
        type: "form",
        resModel: "res.partner",
        arch: `<form js_class="pdp_status_listener"><field name="name"/></form>`,
    });
    expect(subscriptions).toEqual(["auth_done"]);
    destroyApp();
    expect(subscriptions).toEqual([]);
});
