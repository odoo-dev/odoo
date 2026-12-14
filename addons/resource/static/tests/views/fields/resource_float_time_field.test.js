import { expect, test } from "@web/../lib/hoot/hoot";
import { mountView } from "@web/../tests/_framework/view_test_helpers";
import { defineResourceModels } from "../../resource_test_helpers";
import { ResourceCalendarAttendance } from "../../mock_server/mock_models/resource_calendar_attendance";

defineResourceModels();

test(`the end of a night shift shows a moon`, async () => {
    ResourceCalendarAttendance._records = [
        { id: 1, dayofweek: "0", hour_from: 20, hour_to: 4 },
        { id: 2, dayofweek: "1", hour_from: 8, hour_to: 12 },
    ];
    await mountView({
        resModel: "resource.calendar.attendance",
        type: "list",
        arch: `
            <list>
                <field name="hour_from" widget="float_time"/>
                <field name="hour_to" widget="resource_float_time"/>
            </list>
        `,
    });
    expect(".o_data_row:nth-child(1) [name=hour_to]").toHaveText("4h");
    expect(".o_data_row:nth-child(1) [name=hour_to] .oi[data-icon=dark_mode]").toHaveCount(1);
    expect(".o_data_row:nth-child(2) [name=hour_to] .oi[data-icon=dark_mode]").toHaveCount(0);
});
