import { test, expect } from "@odoo/hoot";
import { animationFrame, press, waitFor } from "@odoo/hoot-dom";
import { contains } from "@web/../tests/web_test_helpers";
import { setupPosEnv, mountPosDialog } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { CashMovePopup } from "@point_of_sale/app/components/popups/cash_move_popup/cash_move_popup";

definePosModels();

test.tags("mobile");
test("cash move amount is entered through the number popup on mobile", async () => {
    await setupPosEnv();
    const popup = await mountPosDialog(CashMovePopup, { close: () => {} });

    await waitFor(".input-amount input.o_input");
    expect(".input-amount input.o_input").toHaveAttribute("readonly");
    await contains(".input-amount input.o_input").click();
    await contains(".pos-number-popup .numpad button:contains(4)").click();
    await contains(".pos-number-popup .numpad button:contains(2)").click();
    expect(".pos-number-popup .input-value").toHaveText("42");
    await press("Enter");
    await animationFrame();

    expect(".pos-number-popup").toHaveCount(0);
    expect(popup.state.amount).toBe("42");
    expect(".input-amount input.o_input").toHaveValue("42");
});
