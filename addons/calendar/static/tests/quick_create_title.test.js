import { defineCalendarModels } from "@calendar/../tests/calendar_test_helpers";
import { CalendarEvent } from "@calendar/../tests/mock_server/mock_models/calendar_event";
import { describe, expect, test } from "@odoo/hoot";
import { mockDate } from "@odoo/hoot-mock";
import { contains, fields, mountView, onRpc } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineCalendarModels();

CalendarEvent._fields.name = fields.Char();
CalendarEvent._fields.allday = fields.Boolean();
CalendarEvent._fields.start_date = fields.Date();

async function typeTitle(title, context) {
    onRpc("web_save", ({ args }) => {
        const { allday, start, stop } = args[1];
        expect.step(`${allday} / ${start} / ${stop}`);
    });
    await mountView({
        type: "form",
        resModel: "calendar.event",
        arch: `<form js_class="calendar_event_quick_create_form_view">
            <field name="name"/><field name="allday"/>
            <field name="start"/><field name="stop"/><field name="start_date"/>
        </form>`,
        context: {
            default_allday: true,
            default_start: "2026-11-27 00:00:00",
            default_stop: "2026-11-27 00:00:00",
            default_start_date: "2026-11-27",
            ...context,
        },
    });
    await contains(".o_field_widget[name=name] input").edit(title);
    await contains(".o_form_button_save").click();
}

for (const [timezone, expected] of [
    ["Etc/UTC", "false / 2026-11-27 08:00:00 / 2026-11-27 10:00:00"],
    ["Europe/Brussels", "false / 2026-11-27 07:00:00 / 2026-11-27 09:00:00"],
    // the event starts the day before in UTC
    ["Asia/Tokyo", "false / 2026-11-26 23:00:00 / 2026-11-27 01:00:00"],
]) {
    test(`a time in the title sets the quick created event (${timezone})`, async () => {
        mockDate("2026-11-26 10:00:00", timezone);
        await typeTitle("8-10am meeting", { is_quick_create_form: true });
        await expect.waitForSteps([expected]);
    });
}

test("the title is read in the calendar quick create only, and with a time only", async () => {
    mockDate("2026-11-26 10:00:00", "Etc/UTC");
    await typeTitle("9am meeting", {});
    await expect.waitForSteps(["true / 2026-11-27 00:00:00 / 2026-11-27 00:00:00"]);
});
