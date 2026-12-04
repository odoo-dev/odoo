import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains } from "@web/../tests/web_test_helpers";
import { setupAndMountPosApp } from "@point_of_sale/../tests/unit/utils";
import * as Utils from "@point_of_sale/../tests/unit/ui_utils";
import { definePosStockModels } from "../data/generate_model_definitions";

definePosStockModels();

test.tags("mobile");
test("ship later and payment amount through the number popup on mobile", async () => {
    const store = await setupAndMountPosApp({ ship_later: true });

    await Utils.clickDisplayedProduct("TEST");
    await Utils.clickPayButton();
    const order = store.getOrder();

    await contains(".payment-buttons button:contains('Ship Later')").click();
    await Utils.confirmDialog("Confirm");
    expect(Boolean(order.shipping_date)).toBe(true);
    expect(".payment-buttons button.active:contains('Ship Later')").toHaveCount(1);

    await Utils.clickPaymentMethod("Card");
    await Utils.clickPaymentline({ name: "Card" });
    await contains(".pos-number-popup .numpad button[value='2']").click();
    await contains(".pos-number-popup .numpad button[value='0']").click();
    expect(Utils.numberPopupValue()).toBe("20");
    await Utils.confirmNumberPopup();
    await animationFrame();

    expect(".pos-number-popup").toHaveCount(0);
    expect(order.payment_ids[0].amount).toBe(20);
});
