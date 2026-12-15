/** @odoo-module **/

import { describe, expect, test } from "@odoo/hoot";
import { defineHrModels } from "@hr/../tests/hr_test_helpers";
import { contains, defineModels, fields, makeMockServer, models, mountView } from "@web/../tests/web_test_helpers";
import { queryAll } from "@odoo/hoot-dom";

class NightTime extends models.Model {
    _name = "night.time";

    hour = fields.Float();
}

defineHrModels();
defineModels([NightTime]);
describe.current.tags("desktop");

test("next-day hours can be displayed and selected", async () => {
    const { env } = await makeMockServer();
    const resId = env["night.time"].create({ hour: 28 });
    await mountView({
        type: "form",
        resModel: "night.time",
        resId,
        arch: `<form><field name="hour" widget="float_time_selection" options="{'max_hour': 47}"/></form>`,
    });

    expect(document.querySelector("[name='hour'] input").value).toInclude("next day");
    await contains("[name='hour'] input").click();
    const hours = queryAll("select.o_hour_selection")[0];
    expect(hours.querySelector("option[value='28']").textContent).toInclude("next day");
    expect(hours.querySelector("option[value='28']").selected).toBe(true);
    await contains("select.o_hour_selection:first").select("29");
    expect(hours.value).toBe("29");
});
