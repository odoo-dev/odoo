import { expect, test } from "@odoo/hoot";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import { getFilledOrder, setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";

definePosModels();

test("invoice paid online is only downloaded with the Download Invoice setting", async () => {
    const store = await setupPosEnv();
    const order = await getFilledOrder(store);
    order.setToInvoice(true);
    patchWithCleanup(store.env.services.account_move, {
        downloadPdf: async (id) => expect.step(`download ${id}`),
    });
    const validation = new OrderPaymentValidation({ pos: store, orderUuid: order.uuid });

    store.config.use_download_invoice = true;
    await validation.afterPaidOrderSavedOnServer([{ id: order.id, account_move: 7 }]);
    expect.verifySteps(["download 7"]);

    store.config.use_download_invoice = false;
    await validation.afterPaidOrderSavedOnServer([{ id: order.id, account_move: 7 }]);
    expect(order.state).toBe("paid");
    expect.verifySteps([]);
});
