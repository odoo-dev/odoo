import { test, expect, advanceTime } from "@odoo/hoot";
import { queryOne, waitFor } from "@odoo/hoot-dom";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";

definePosModels();

test("setOrder does not select a table order being synced", async () => {
    const store = await setupPosEnv();
    const screen = await mountWithCleanup(TicketScreen);
    const table = store.models["restaurant.table"].get(2);
    const order = store.addNewOrder({ table_id: table });
    store.setOrder(null);

    store.syncingOrders.add(order.uuid);
    await screen.setOrder(order);
    expect(store.getOrder()).toBe(undefined);

    store.syncingOrders.delete(order.uuid);
    await screen.setOrder(order);
    expect(store.getOrder()).toBe(order);
});

test("shows last fired course and updates duration on ticket screen", async () => {
    const store = await setupPosEnv();
    const table = store.models["restaurant.table"].get(2);
    store.addNewOrder({ table_id: table });
    const course1 = store.addCourse();
    store.markCourseFired(course1);
    await advanceTime(5 * 60_000);

    await mountWithCleanup(TicketScreen);
    await waitFor("[data-icon='timer']");
    const getTimingLines = () =>
        [...queryOne("[data-icon='timer']").nextElementSibling.children].map((el) =>
            el.textContent.trim()
        );
    expect(getTimingLines()).toEqual([course1.name, "5' ago"]);

    const course2 = store.addCourse();
    store.markCourseFired(course2);
    await advanceTime(2 * 60_000);
    expect(getTimingLines()).toEqual([course2.name, "2' ago"]);
});
