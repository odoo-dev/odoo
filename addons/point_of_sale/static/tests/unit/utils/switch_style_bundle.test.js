import { after, beforeEach, expect, test, waitUntil } from "@odoo/hoot";
import { onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { assets } from "@web/core/assets";
import { location } from "@web/core/browser/browser";
import { switchStyleBundle } from "@point_of_sale/utils";
import { definePosModels } from "../data/generate_model_definitions";
import { setupCustomerDisplay } from "../customer_display/utils";

definePosModels();

const DARK_CSS = "data:text/css,.o_pos_test_scheme{color:black}";

function addStylesheet(href) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    document.head.append(link);
    after(() => link.remove());
    return link;
}

function getSwappedStylesheet() {
    return document.head.querySelector(`link[href="${DARK_CSS}"]`);
}

beforeEach(() => {
    patchWithCleanup(assets, { globalCache: new Map() });
    patchWithCleanup(document, {
        startViewTransition(update) {
            expect.step("view transition");
            update();
            return { updateCallbackDone: Promise.resolve() };
        },
    });
    after(() => getSwappedStylesheet()?.remove());
});

test("switchStyleBundle swaps the stylesheets of a bundle in a view transition", async () => {
    onRpc("/web/bundle/point_of_sale.assets_prod_dark", () => {
        expect.step("fetch dark bundle");
        return [
            { type: "link", src: DARK_CSS },
            { type: "script", src: "/point_of_sale/tests/dark_bundle.js" },
        ];
    });
    const lightLink = addStylesheet("/point_of_sale/tests/point_of_sale.assets_prod.min.css");
    const otherLink = addStylesheet("/point_of_sale/tests/point_of_sale.other_assets.min.css");

    await switchStyleBundle("point_of_sale.assets_prod", "point_of_sale.assets_prod_dark");

    expect.verifySteps(["fetch dark bundle", "view transition"]);
    expect(getSwappedStylesheet().media).toBe("all");
    expect(lightLink.isConnected).toBe(false);
    expect(otherLink.isConnected).toBe(true);
    expect(document.head.querySelector("script[src$='dark_bundle.js']")).toBe(null);
});

test("customer display switches its theme without reloading", async () => {
    onRpc("/web/bundle/point_of_sale.customer_display_assets_dark", () => [
        { type: "link", src: DARK_CSS },
    ]);
    patchWithCleanup(location, {
        reload() {
            expect.step("reload");
        },
    });
    const [, , display] = await setupCustomerDisplay();

    display._onDataReceived(JSON.stringify({ displayTheme: "dark" }));

    await waitUntil(() => getSwappedStylesheet()?.media === "all");
    expect.verifySteps(["view transition"]);
    expect(display.currentTheme).toBe("dark");
    expect(new URL(location.href).searchParams.get("theme")).toBe("dark");
});
