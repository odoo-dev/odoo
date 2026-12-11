import { test, expect } from "@odoo/hoot";
import { animationFrame, click, fill, press, queryAllTexts } from "@odoo/hoot-dom";
import { contains, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";

definePosModels();

const input = ".pos-search-bar .o_searchview_input";

test("searches on the same field are shown as one facet and can be edited", async () => {
    await setupPosEnv();
    await mountWithCleanup(TicketScreen);

    await contains(input).edit("A");
    await fill("B");
    await press("Enter");
    await animationFrame();
    expect(".o_searchview_facet").toHaveCount(1);
    expect(".o_searchview_facet_label").toHaveText("Receipt Number");
    expect(queryAllTexts(".o_facet_value")).toEqual(["A", "B"]);
    expect(input).toBeFocused();

    await click(".o_searchview_facet_label");
    await animationFrame();
    expect(input).toHaveValue("B");
    expect(queryAllTexts(".o_facet_value")).toEqual(["A"]);
    expect(input).toBeFocused();

    await press("Escape");
    await animationFrame();
    expect(".pos-search-bar .fields").toHaveCount(0);
    expect(input).toHaveValue("B");
    await press("Escape");
    await animationFrame();
    expect(input).toHaveValue("");

    await press("Backspace");
    await animationFrame();
    expect(".o_searchview_facet").toHaveCount(0);
});

test("empty list offers to clear the search", async () => {
    await setupPosEnv();
    await mountWithCleanup(TicketScreen);

    await contains(input).edit("no match");
    expect(".orders").toHaveText(/No orders match your search/);

    await contains(".orders button:contains(Clear Search)").click();
    expect(".o_searchview_facet").toHaveCount(0);
    expect(".orders").toHaveText(/No orders found/);
});
