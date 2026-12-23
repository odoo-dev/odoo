import { after, expect, test } from "@odoo/hoot";
import { manuallyDispatchProgrammaticEvent } from "@odoo/hoot-dom";
import { websiteEditService } from "@website/core/website_edit_service";

test("the service stops listening to the parent document when its iframe is removed", async () => {
    const onTransfer = () => expect.step("transfer");
    document.addEventListener("transfer_website_edit_service", onTransfer);
    after(() => document.removeEventListener("transfer_website_edit_service", onTransfer));
    const loadPlugin = () => {
        const event = new CustomEvent("edit_interaction_plugin_loaded");
        event.shared = { domObserver: { ignore: (fn) => fn() }, history: {} };
        document.dispatchEvent(event);
    };
    websiteEditService.start({}, { "public.interactions": {} });
    loadPlugin();
    expect.verifySteps(["transfer"]);

    // "beforeunload" is not fired in that case.
    await manuallyDispatchProgrammaticEvent(window, "pagehide");
    loadPlugin();
    expect.verifySteps([]);
});
