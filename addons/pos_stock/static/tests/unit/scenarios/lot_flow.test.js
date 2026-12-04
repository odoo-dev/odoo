import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains, onRpc } from "@web/../tests/web_test_helpers";
import { setupAndMountPosApp } from "@point_of_sale/../tests/unit/utils";
import * as Utils from "@point_of_sale/../tests/unit/ui_utils";
import { definePosStockModels } from "../data/generate_model_definitions";

definePosStockModels();

async function setLotInPopup(lotName) {
    await contains(".modal .o-autocomplete--input").edit(lotName, { confirm: false });
    await contains(".modal .modal-footer .btn-primary").click();
    await animationFrame();
}

test.tags("mobile");
test("lot of an order line is edited from the cart pane on mobile", async () => {
    onRpc("pos.order.line", "get_existing_lots", () => []);
    const store = await setupAndMountPosApp();

    await Utils.clickDisplayedProduct("Lot Tracked Product");
    await setLotInPopup("LOT1");
    const line = store.getOrder().lines[0];
    expect(line.pack_lot_ids.map((lot) => lot.lot_name)).toEqual(["LOT1"]);

    await Utils.ensurePane("cart");
    await contains(".orderline .line-lot-icon").click();
    await setLotInPopup("LOT2");

    expect(".modal").toHaveCount(0);
    expect(line.pack_lot_ids.map((lot) => lot.lot_name)).toEqual(["LOT2"]);
    expect(".orderline .line-lot-icon.text-success").toHaveCount(1);
});
