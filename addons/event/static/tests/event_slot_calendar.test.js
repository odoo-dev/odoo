import { beforeEach, expect, test } from "@odoo/hoot";
import {
    click,
    drag,
    keyDown,
    keyUp,
    queryAll,
    queryAllTexts,
    queryRect,
    waitFor,
} from "@odoo/hoot-dom";
import { animationFrame, mockDate, mockTimeZone } from "@odoo/hoot-mock";
import {
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
    preloadBundle,
} from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    changeScale,
    clickDate,
    findTimeGridColumn,
    findTimeGridScroller,
    findTimeRow,
    selectDateRange,
    selectTimeRange,
} from "@web/../tests/views/calendar/calendar_test_helpers";

class EventEvent extends models.Model {
    _name = "event.event";

    name = fields.Char();
    date_begin = fields.Datetime();
    date_end = fields.Datetime();
    date_tz = fields.Char();

    _records = [
        {
            id: 1,
            name: "Expo",
            date_begin: "2019-03-04 07:00:00",
            date_end: "2019-04-20 18:00:00",
            date_tz: "Europe/Brussels",
        },
    ];
}

class EventSlot extends models.Model {
    _name = "event.slot";

    event_id = fields.Many2one({ relation: "event.event" });
    color = fields.Integer();
    date = fields.Date();
    date_tz = fields.Char();
    start_hour = fields.Float();
    end_hour = fields.Float();
    start_datetime = fields.Datetime({ readonly: true });
    end_datetime = fields.Datetime({ readonly: true });

    _records = [
        {
            id: 1,
            event_id: 1,
            date: "2019-03-14",
            date_tz: "Europe/Brussels",
            start_hour: 9,
            end_hour: 11,
            start_datetime: "2019-03-14 08:00:00",
            end_datetime: "2019-03-14 10:00:00",
        },
    ];

    _views = {
        "form,1": `
            <form>
                <field name="event_id" invisible="1"/>
                <field name="start_hour" widget="float_time"/>
                <field name="end_hour" widget="float_time"/>
                <field name="date"/>
            </form>`,
        "form,multi_create": `<form><field name="color"/></form>`,
        calendar: `
            <calendar js_class="event_slot_calendar" date_start="start_datetime" date_stop="end_datetime"
                scales="day,week,month,year" mode="month" color="color" quick_create_view_id="1"
                multi_create_view="multi_create">
                <field name="date_tz" invisible="1"/>
            </calendar>`,
    };
}

defineMailModels();
defineModels([EventEvent, EventSlot]);
preloadBundle("web.fullcalendar_lib");

beforeEach(() => {
    mockTimeZone(+1);
    mockDate("2019-03-12 08:00:00");
    onRpc("has_group", () => true);
});

const mountCalendar = () =>
    mountView({
        type: "calendar",
        resModel: "event.slot",
        context: { default_event_id: 1 },
        config: { views: [[false, "calendar"]] },
    });

async function clickTime(date, time) {
    const row = findTimeRow(time);
    row.scrollIntoView();
    await animationFrame();
    const column = findTimeGridColumn(date);
    const { x, width } = queryRect(column);
    await click(column, { position: { x: x + width / 2, y: queryRect(row).y + 1 } });
    await animationFrame();
}

const quickCreateValues = () =>
    ["start_hour", "end_hour"].map(
        (name) => document.querySelector(`.modal [name=${name}] input`).value
    );

test.tags("desktop");
test("month is the default scale, and days outside of the event are disabled in all scales", async () => {
    await mountCalendar();
    expect(".scale_button_selection").toHaveText("Month");
    expect("h5:contains(Select days to add slots)").toHaveCount(1);
    expect(".o_calendar_day.o_calendar_disabled[data-date='2019-03-03']").toHaveCount(1);
    expect(".o_calendar_day.o_calendar_disabled[data-date='2019-03-04']").toHaveCount(0);

    await changeScale("year");
    expect("h5:contains(Select days to add slots)").toHaveCount(1);
    expect(".o_calendar_day.o_calendar_disabled[data-date='2019-03-03']").toHaveCount(1);
    expect(".o_calendar_day.o_calendar_disabled[data-date='2019-04-20']").toHaveCount(0);
    expect(".o_calendar_day.o_calendar_disabled[data-date='2019-04-21']").toHaveCount(1);

    await changeScale("week");
    expect("h5:contains(Select a time range to add a slot)").toHaveCount(1);
    expect(".o_event[data-event-id='1']").toHaveText("09:00 AM - 11:00 AM");
});

test.tags("desktop");
test("week scale: select a time range to create a slot", async () => {
    onRpc("event.slot", "web_save", ({ args, kwargs }) => {
        expect(args[1]).toMatchObject({ date: "2019-03-13", start_hour: 9.5, end_hour: 12 });
        expect(kwargs.context.default_event_id).toBe(1);
        expect.step("web_save");
    });
    await mountCalendar();
    await changeScale("week");
    await selectTimeRange("2019-03-13 09:30:00", "2019-03-13 12:00:00");
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["9h 30m", "12h"]);
    await contains(".modal .o_form_button_save").click();
    expect.verifySteps(["web_save"]);
});

test.tags("desktop");
test("week scale: a time range over multiple days cannot be selected", async () => {
    await mountCalendar();
    await changeScale("week");
    await selectTimeRange("2019-03-12 09:00:00", "2019-03-13 12:00:00");
    expect(".modal").toHaveCount(0);
});

test.tags("desktop");
test("day scale: click on a time to create a one hour slot", async () => {
    await mountCalendar();
    await changeScale("day");
    await clickTime("2019-03-12", "10:00:00");
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["10h", "11h"]);
    await contains(".modal .o_form_button_cancel").click();

    // the slot has to end on the same day
    await clickTime("2019-03-12", "23:30:00");
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["23h 30m", "23h 59m"]);
});

test.tags("desktop");
test("day scale: select a time range until midnight", async () => {
    await mountCalendar();
    await changeScale("day");
    findTimeRow("23:30:00").scrollIntoView();
    const column = findTimeGridColumn("2019-03-12");
    const { x, width } = queryRect(column);
    const position = (time, offset) => ({
        position: { x: x + width / 2, y: queryRect(findTimeRow(time)).y + offset },
    });
    const { moveTo, drop } = await drag(column, position("22:00:00", 1));
    await animationFrame();
    await moveTo(column, position("23:30:00", queryRect(findTimeRow("23:30:00")).height - 2));
    await animationFrame();
    await drop();
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["22h", "23h 59m"]);
});

test.tags("desktop");
test("month scale: create slots on multiple days", async () => {
    onRpc("event.slot", "create", ({ args }) => {
        expect.step(args[0].map(({ date, start_hour, end_hour }) => [date, start_hour, end_hour]));
    });
    await mountCalendar();
    await selectDateRange("2019-03-19", "2019-03-20");
    await waitFor(".o_multi_selection_buttons");
    await contains(".o_multi_selection_buttons .btn:contains(Add)").click();
    await contains(".o_multi_create_popover .btn:contains(Add)").click();
    await animationFrame();
    expect.verifySteps([["2019-03-19", "2019-03-20"].map((date) => [date, 12, 13])]);
});

test.tags("desktop");
test("week scale: the event range is extended after confirmation", async () => {
    onRpc("event.event", "write", ({ args }) => {
        expect.step(args[1]);
        return true;
    });
    onRpc("event.slot", "web_save", () => expect.step("web_save"));
    await mountCalendar();
    await click(".o_calendar_button_prev");
    await animationFrame();
    await changeScale("week");
    // previous month: 2019-02-12 is out of the event time range
    await selectTimeRange("2019-02-12 09:00:00", "2019-02-12 10:00:00");
    await waitFor(".modal");
    await contains(".modal .o_form_button_save").click();
    await contains(".modal button:contains(Update Event)").click();
    await animationFrame();
    expect.verifySteps([
        { date_begin: "2019-02-12 08:00:00", date_end: "2019-04-20 18:00:00" },
        "web_save",
    ]);
});

test.tags("desktop");
test("year scale: create slots on a range of days over multiple months", async () => {
    EventEvent._records[0].date_begin = "2019-01-04 07:00:00";
    onRpc("event.slot", "create", ({ args }) => {
        expect.step(args[0].map(({ date, start_hour, end_hour }) => [date, start_hour, end_hour]));
    });
    await mountCalendar();
    await changeScale("year");
    await selectDateRange("2019-01-30", "2019-02-02");
    await waitFor(".o_multi_selection_buttons");
    await contains(".o_multi_selection_buttons .btn:contains(Add)").click();
    await contains(".o_multi_create_popover .btn:contains(Add)").click();
    await animationFrame();
    expect.verifySteps([
        ["2019-01-30", "2019-01-31", "2019-02-01", "2019-02-02"].map((date) => [date, 12, 13]),
    ]);
    expect(".o_multi_selection_buttons").toHaveCount(0);
    expect(".o-highlight").toHaveCount(0);
});

test.tags("desktop");
test("year scale: click on a day, unselect, and delete slots of a range", async () => {
    onRpc("event.slot", "web_unlink", ({ args }) => {
        expect.step(args[0]);
    });
    await mountCalendar();
    await changeScale("year");
    await clickDate("2019-03-20");
    await waitFor(".o_multi_selection_buttons");
    expect(queryAllTexts(".o_selection_box b")).toEqual(["0"]);
    await contains(".o_unselect_all").click();
    expect(".o_multi_selection_buttons").toHaveCount(0);
    expect(".o-highlight").toHaveCount(0);

    await clickDate("2019-03-14");
    expect(".o_multi_selection_buttons").toHaveCount(0);
    expect(".o_calendar_popover").toHaveCount(1);
    await contains(".o_calendar_header").click();
    expect(".o_calendar_popover").toHaveCount(0);

    // backwards, from a day with a slot
    await selectDateRange("2019-03-14", "2019-03-12");
    await waitFor(".o_multi_selection_buttons");
    expect(queryAllTexts(".o_selection_box b")).toEqual(["1"]);
    await contains(".o_multi_selection_buttons .btn[data-tooltip=Delete]").click();
    await contains(".modal .btn-primary, .modal .btn-danger").click();
    expect.verifySteps([[1]]);
});

const selectedDates = () => queryAll(".o-highlight").map((el) => el.dataset.date);

test.tags("desktop");
test("year scale: select days with the control and shift keys", async () => {
    onRpc("event.slot", "create", ({ args }) => {
        expect.step(args[0].map(({ date }) => date));
    });
    await mountCalendar();
    await changeScale("year");
    await clickDate("2019-03-19");
    await keyDown("Control");
    await clickDate("2019-03-26");
    // a day with slots is selected too, instead of displaying its slots
    await clickDate("2019-03-14");
    expect(".o_calendar_popover").toHaveCount(0);
    expect(selectedDates()).toEqual(["2019-03-14", "2019-03-19", "2019-03-26"]);
    expect(queryAllTexts(".o_selection_box b")).toEqual(["1"]);
    await clickDate("2019-03-14");
    await selectDateRange("2019-03-30", "2019-04-01");
    await keyUp("Control");
    const dates = ["2019-03-19", "2019-03-26", "2019-03-30", "2019-03-31", "2019-04-01"];
    expect(selectedDates()).toEqual(dates);
    await contains(".o_multi_selection_buttons .btn:contains(Add)").click();
    await contains(".o_multi_create_popover .btn:contains(Add)").click();
    await animationFrame();
    expect.verifySteps([dates]);

    await clickDate("2019-04-03");
    await keyDown("Shift");
    await clickDate("2019-04-05");
    expect(selectedDates()).toEqual(["2019-04-03", "2019-04-04", "2019-04-05"]);
    await clickDate("2019-04-02");
    await keyUp("Shift");
    expect(selectedDates()).toEqual(["2019-04-02", "2019-04-03"]);

    // removing the last selected day hides the buttons
    await clickDate("2019-04-03");
    await keyDown("Control");
    await clickDate("2019-04-03");
    await keyUp("Control");
    expect(selectedDates()).toEqual([]);
    expect(".o_multi_selection_buttons").toHaveCount(0);
});

test.tags("desktop");
test("year scale: displaying the slots of a day clears the selection", async () => {
    await mountCalendar();
    await changeScale("year");
    await clickDate("2019-03-20");
    await waitFor(".o_multi_selection_buttons");
    await clickDate("2019-03-14");
    expect(".o_calendar_popover").toHaveCount(1);
    expect(".o_multi_selection_buttons").toHaveCount(0);
    expect(".o-highlight").toHaveCount(0);
});

test.tags("desktop");
test("year scale: dragging within a single day with slots selects it", async () => {
    await mountCalendar();
    await changeScale("year");
    const cell = queryAll(".o_calendar_day[data-date='2019-03-14']")[0];
    cell.scrollIntoView({ block: "center" });
    const { x, y, width, height } = queryRect(cell);
    const { moveTo, drop } = await drag(cell, { position: { x: x + 3, y: y + 3 } });
    await moveTo(cell, { position: { x: x + width - 3, y: y + height - 3 } });
    await animationFrame();
    await drop();
    // browsers trigger a click when the pointer is released on the element it was pressed on
    cell.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    await animationFrame();
    expect(selectedDates()).toEqual(["2019-03-14"]);
    expect(".o_calendar_popover").toHaveCount(0);
});

test.tags("desktop");
test("default hours are set when only a day is selected", async () => {
    await mountCalendar();
    await changeScale("week");
    await contains(".o_calendar_header_cell[data-date='2019-03-13']").click();
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["12h", "13h"]);
    await contains(".modal .o_form_button_cancel").click();

    await changeScale("year");
    await clickDate("2019-03-14");
    await contains(".o_calendar_popover_create").click();
    await waitFor(".modal");
    expect(quickCreateValues()).toEqual(["12h", "13h"]);
});

test.tags("desktop");
test("the current time is the one of the event timezone", async () => {
    // 2019-03-13 01:00:00 in Tokyo
    mockDate("2019-03-12 16:00:00");
    EventEvent._records[0].date_tz = "Asia/Tokyo";
    const slot = {
        event_id: 1,
        date: "2019-03-13",
        date_tz: "Asia/Tokyo",
        start_hour: 0,
        start_datetime: "2019-03-12 15:00:00",
    };
    EventSlot._records = [
        { ...slot, id: 1, end_hour: 0.5, end_datetime: "2019-03-12 15:30:00" },
        { ...slot, id: 2, end_hour: 2, end_datetime: "2019-03-12 17:00:00" },
    ];
    await mountCalendar();
    await changeScale("day");
    expect(".o_calendar_lane[data-date='2019-03-12']").toHaveCount(1);
    await contains(".o_calendar_button_today").click();
    expect(".o_calendar_lane[data-date='2019-03-13'][aria-current=date]").toHaveCount(1);
    expect(".o_event[data-event-id='1']").toHaveClass("o_past_event");
    expect(".o_event[data-event-id='2']").not.toHaveClass("o_past_event");

    // already on the current day: scroll to the current hour
    const scroller = findTimeGridScroller();
    scroller.scrollTop = scroller.scrollHeight;
    await contains(".o_calendar_button_today").click();
    await animationFrame();
    expect(scroller.scrollTop).toBe(0);
});

test.tags("mobile");
test("mobile: click on a day to create a slot in month scale, or to open it in year scale", async () => {
    await mountCalendar();
    await clickDate("2019-03-20");
    await waitFor(".modal");
    expect(".modal [name=date]").toHaveText(/Mar 20/);
    expect(quickCreateValues()).toEqual(["12h", "13h"]);
    await contains(".modal .o_form_button_cancel, .modal .oi[data-icon=arrow_back]").click();

    await changeScale("year");
    await clickDate("2019-03-20");
    await animationFrame();
    expect(".o_multi_selection_buttons").toHaveCount(0);
    expect(".scale_button_selection").toHaveText(/D/);
    expect(".o_calendar_lane[data-date='2019-03-20']").toHaveCount(1);
});
