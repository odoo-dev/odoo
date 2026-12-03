import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { location } from "@web/core/browser/browser";
import { LandingPage } from "@pos_self_order/app/pages/landing_page/landing_page";
import { definePosSelfModels } from "../data/generate_model_definitions";
import { getFilledSelfOrder, setupSelfPosEnv } from "../utils";

definePosSelfModels();

async function setupDynamicQrOrder() {
    const store = await setupSelfPosEnv("mobile", "dynamic_qr", "meal");
    const order = await getFilledSelfOrder(store);
    order.table_id = store.models["restaurant.table"].getFirst();
    // Set by `initMobileData` once the order of the scanned dynamic QR code is loaded
    store.ordering = true;
    return { store, order };
}

test("the dynamic QR code of the order can be shared from a guest's phone", async () => {
    const { store, order } = await setupDynamicQrOrder();

    const shareUrl = new URL(store.dynamicQrShareUrl);
    expect(shareUrl.origin).toBe(location.origin);
    expect(shareUrl.pathname).toBe(`/pos-self/${store.config.id}`);
    expect(Object.fromEntries(shareUrl.searchParams)).toEqual({
        access_token: store.access_token,
        order_identifier: order.access_token,
    });

    store.ordering = false;
    expect(store.dynamicQrShareUrl).toBe(false, { message: "no order scanned" });
    store.ordering = true;

    order.state = "paid";
    expect(store.dynamicQrShareUrl).toBe(false, { message: "the order is closed" });
});

test("the dynamic QR code is only shared in dynamic QR mode", async () => {
    const store = await setupSelfPosEnv("mobile", "table", "meal");
    await getFilledSelfOrder(store);
    store.ordering = true;
    expect(store.dynamicQrShareUrl).toBe(false);
});

test("Share Order shows the QR code of the order", async () => {
    const { store, order } = await setupDynamicQrOrder();
    await mountWithCleanup(LandingPage, {});

    await contains(".o_self_order_share_btn:contains('Share Order')").click();
    expect(".self_order_share_order_popup h2").toHaveText("Share your order");
    const tableNumber = order.table_id.table_number;
    expect(".self_order_share_order_popup .badge").toHaveText(`Table ${tableNumber}`);
    expect(".o_self_order_share_qr").toHaveAttribute("src", /^data:image\//);

    await contains(".self_order_share_order_popup .btn-secondary:contains('Close')").click();
    expect(".self_order_share_order_popup").toHaveCount(0);

    order.state = "paid";
    await animationFrame();
    expect(".o_self_order_share_btn").toHaveCount(0, { message: "nothing to share once paid" });
    expect(store.dynamicQrShareUrl).toBe(false);
});
