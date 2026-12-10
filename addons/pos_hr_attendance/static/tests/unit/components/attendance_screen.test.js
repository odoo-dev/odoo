import { expect, test } from "@odoo/hoot";
import { animationFrame, waitFor } from "@odoo/hoot-dom";
import {
    contains,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import {
    clickRegister,
    mountPosApp,
    notifications,
    scanBarcode,
} from "@point_of_sale/../tests/unit/ui_utils";
import { AttendanceScreen } from "@pos_hr_attendance/app/screens/attendance_screen/attendance_screen";

definePosModels();

const NO_CONNECTION = {
    type: "danger",
    message:
        "No connection. Your check-in/out was not saved. Try again when the connection is back.",
};

// rpc turns a 502 into a ConnectionLostError
const connectionLost = () => new Response("", { status: 502 });

async function openAttendanceScreen() {
    const store = await setupPosEnv();
    await mountPosApp(store);
    store.navigate("AttendanceScreen");
    await animationFrame();
    return store;
}

async function enterPin(pin) {
    for (const digit of [...pin, "OK"]) {
        await contains(`.o_hr_attendance_PINbox_button:contains("${digit}")`).click();
    }
}

test("shows the attendance kiosk", async () => {
    await setupPosEnv();
    await mountWithCleanup(AttendanceScreen);

    expect(".o_attendance_background").toHaveCount(1);
    expect(".o_attendance_identify_btn").toHaveText("Identify Manually");
});

test("shows an error instead of crashing when the kiosk info cannot be loaded", async () => {
    onRpc("pos.config", "get_attendance_kiosk_info", () => {
        throw new Error("offline");
    });
    await setupPosEnv();
    await mountWithCleanup(AttendanceScreen);

    expect(".o_attendance_background").toHaveCount(0);
    expect(".attendance-screen-error").toHaveCount(1);
});

test.tags("desktop");
test("attendance tab in the navbar opens the attendance screen", async () => {
    const store = await setupPosEnv();
    await mountPosApp(store);

    await contains(".attendance-button").click();
    await animationFrame();

    expect(store.router.currentScreen()).toBe("AttendanceScreen");
    expect(".attendance-button").toHaveClass("active");
    expect(".orders-button").not.toHaveClass("active");
});

test("scanning a badge on the attendance screen does not switch the cashier", async () => {
    patchWithCleanup(session, { nomenclature_id: 1 });
    onRpc("/hr_attendance/attendance_barcode_scanned", () => ({}));
    const store = await setupPosEnv();
    store.setCashier(store.models["hr.employee"].get(2));
    await mountPosApp(store);
    store.navigate("AttendanceScreen");
    await animationFrame();

    await scanBarcode("041333");

    expect(store.accessRight.loggedCashier.name).toBe("Administrator");
});

test("identifying manually while offline keeps the kiosk on its current step", async () => {
    onRpc("/hr_attendance/employees_infos", connectionLost);
    const store = await openAttendanceScreen();

    await contains(".o_attendance_identify_btn").click();
    await waitFor(".o_notification");
    await animationFrame();

    expect(notifications()).toEqual([NO_CONNECTION]);
    expect(".modal").toHaveCount(0);
    expect(".o_hr_kiosk_manual_selection").toHaveCount(0);
    expect(".o_attendance_identify_btn").toHaveCount(1);

    await clickRegister();
    expect(store.router.currentScreen()).toBe("ProductScreen");
});

test("scanning a badge while offline notifies and accepts a new scan", async () => {
    patch(session, { nomenclature_id: 1 });
    let online = false;
    onRpc("/hr_attendance/attendance_barcode_scanned", () =>
        online
            ? {
                  id: 3,
                  employee_name: "Pieter",
                  attendance: { id: 1, check_in: "2026-12-10 08:00:00", check_out: false },
                  kiosk_delay: 10000,
              }
            : connectionLost()
    );
    await openAttendanceScreen();

    await scanBarcode("041333");
    await waitFor(".o_notification");
    await animationFrame();

    expect(notifications()).toEqual([NO_CONNECTION]);
    expect(".modal").toHaveCount(0);

    online = true;
    await scanBarcode("041333");
    await waitFor(".o_attendance_btn_next");
    expect(".o_attendance_card").toHaveText(/Checked in at/);
});

test("confirming a PIN while offline keeps the PIN screen to retry", async () => {
    let online = false;
    onRpc("/hr_attendance/employees_infos", () => ({
        records: [{ id: 3, display_name: "Pieter", status: "checked_in", mode: "kiosk" }],
        length: 1,
    }));
    onRpc("/hr_attendance/attendance_employee_data", () => ({
        id: 3,
        employee_name: "Pieter",
        use_pin: true,
        attendance_state: "checked_in",
    }));
    onRpc("/hr_attendance/manual_selection", () =>
        online
            ? {
                  id: 3,
                  employee_name: "Pieter",
                  attendance: {
                      id: 1,
                      check_in: "2026-12-10 08:00:00",
                      check_out: "2026-12-10 12:00:00",
                  },
                  kiosk_delay: 10000,
              }
            : connectionLost()
    );
    await openAttendanceScreen();
    await contains(".o_attendance_identify_btn").click();
    await contains(".o_hr_kiosk_manual_selection .card:contains(Pieter)").click();
    await waitFor(".o_hr_attendance_PINbox");

    await enterPin("1234");
    await waitFor(".o_notification");
    await animationFrame();

    expect(notifications()).toEqual([NO_CONNECTION]);
    expect(".modal").toHaveCount(0);
    expect(".o_hr_attendance_PINbox").toHaveCount(1);

    online = true;
    await enterPin("1234");
    await waitFor(".o_attendance_btn_next");
    expect(".o_attendance_card").toHaveText(/Checked out at/);
});
