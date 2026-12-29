import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import {
    CalendarYearRenderer,
    calendarYearRendererProps,
} from "@web/views/calendar/calendar_year/calendar_year_renderer";
import { makeDraggableHook } from "@web/core/utils/draggable_hook_builder_owl";
import { closest } from "@web/core/utils/ui";
import { useCallbackRecorder } from "@web/search/action_hook";
import { t, useListener, useProps } from "@odoo/owl";

const { DateTime } = luxon;

const DAY_SELECTOR = ".o_calendar_day[data-date]";

/**
 * Select a range of days by dragging over them, possibly over multiple months:
 * the selection of the full calendar library is limited to a single month.
 */
const useDayRangeSelection = makeDraggableHook({
    name: "useDayRangeSelection",
    onComputeParams({ ctx }) {
        ctx.followCursor = false;
    },
    onWillStartDrag({ addClass, ctx }) {
        addClass(ctx.ref(), "pe-auto");
        ctx.current.startDate = ctx.current.element.dataset.date;
    },
    onDrag({ ctx }) {
        const { current, pointer, ref } = ctx;
        const { date } = closest(ref().querySelectorAll(DAY_SELECTOR), pointer).dataset;
        if (date !== current.endDate) {
            current.endDate = date;
            return { dates: [current.startDate, date].sort() };
        }
    },
});

/**
 * Add overlay on days outside of event time range.
 */
function getEventRangeClassNames(model, info) {
    const { start, end } = model.data.event || {};
    if (!start || !end) {
        return [];
    }
    const date = DateTime.fromJSDate(info.date).toISODate();
    return date < start.toISODate() || date > end.toISODate() ? ["o_calendar_disabled"] : [];
}

export class EventSlotCalendarCommonRenderer extends CalendarCommonRenderer {
    // Display end time and hide title on the full calendar library event.
    static eventTemplate = "event.EventSlotCalendarCommonRenderer.event";

    /**
     * @override
     */
    get options() {
        return {
            ...super.options,
            // Slots always have a start and end hour.
            allDaySlot: false,
            // Slots are displayed in the event timezone, so should be the current time.
            now: () => {
                const tz = this.props.model.data.event?.tz;
                const now = DateTime.now();
                return (tz ? now.setZone(tz).setZone("local", { keepLocalTime: true }) : now).toJSDate();
            },
        };
    }

    /**
     * @override
     */
    getDayCellClassNames(info) {
        return getEventRangeClassNames(this.props.model, info);
    }

    /**
     * @override
     * A slot cannot be created over multiple days, only a time range within a day can be selected.
     * In month scale, desktop is using the multi create feature which doesn't consider this value.
     */
    isSelectionAllowed({ start, end }) {
        // The end is exclusive: selecting until midnight is still within the day.
        const lastInstant = DateTime.fromJSDate(end).minus({ milliseconds: 1 });
        return (
            this.props.model.hasTimePrecision &&
            lastInstant.hasSame(DateTime.fromJSDate(start), "day")
        );
    }
}

export class EventSlotCalendarYearRenderer extends CalendarYearRenderer {
    props = useProps({
        ...calendarYearRendererProps,
        callbackRecorder: t.object(),
        onSquareSelection: t.function(),
    });

    setup() {
        super.setup();
        useCallbackRecorder(this.props.callbackRecorder, () => this.fc()?.unselect());
        useDayRangeSelection({
            enable: () => this.canSelectDays,
            ref: this.fcRef,
            elements: DAY_SELECTOR,
            edgeScrolling: { speed: 40, threshold: 150 },
            onDrag: ({ dates: [start, end] }) => this.selectDays(start, end),
        });
        // The full calendar library doesn't detect the clicks on draggable days.
        useListener(this.fcRef, "click", (ev) => {
            const dayEl = this.canSelectDays && ev.target.closest(DAY_SELECTOR);
            if (dayEl) {
                this.onDateClick({ dateStr: dayEl.dataset.date, dayEl });
            }
        });
    }

    get canSelectDays() {
        const { canCreate, hasMultiCreate } = this.props.model;
        return !this.props.isDisabled && canCreate && hasMultiCreate;
    }

    /**
     * @override
     * Replaced by the selection over multiple months.
     */
    get interactiveOptions() {
        return { ...super.interactiveOptions, selectable: false };
    }

    /**
     * @param {string} start first selected day, in ISO format
     * @param {string} end last selected day, in ISO format
     */
    selectDays(start, end) {
        this.fc().select(start, DateTime.fromISO(end).plus({ days: 1 }).toISODate());
    }

    /**
     * @override
     */
    getDayCellClassNames(info) {
        return getEventRangeClassNames(this.props.model, info);
    }

    /**
     * @override
     */
    handleDateClick(info) {
        if (!this.canSelectDays) {
            super.handleDateClick(info);
        }
    }

    /**
     * @override
     * Clicking on a day without slots selects it, as in the month scale.
     */
    onDateClick(info) {
        const hasSlots = Object.values(this.props.model.records).some(
            (record) => record.start.toISODate() === info.dateStr
        );
        if (hasSlots || !this.canSelectDays) {
            super.onDateClick(info);
        } else {
            this.selectDays(info.dateStr, info.dateStr);
        }
    }

    /**
     * @override
     * Use the multi create feature on the selected days.
     */
    onSelect({ startStr, endStr }) {
        this.popover.close();
        const cells = [...this.fcRef().querySelectorAll(DAY_SELECTOR)];
        this.props.onSquareSelection(
            cells.filter(({ dataset }) => startStr <= dataset.date && dataset.date < endStr)
        );
    }
}

export class EventSlotCalendarRenderer extends CalendarRenderer {
    static components = {
        ...CalendarRenderer.components,
        day: EventSlotCalendarCommonRenderer,
        week: EventSlotCalendarCommonRenderer,
        month: EventSlotCalendarCommonRenderer,
        year: EventSlotCalendarYearRenderer,
    };

    /**
     * @override
     * The multi create feature is also available in the year scale.
     */
    get concreteRendererProps() {
        const props = super.concreteRendererProps;
        if (this.props.model.scale === "year") {
            props.callbackRecorder = this.props.callbackRecorder;
            props.onSquareSelection = this.props.onSquareSelection;
        }
        return props;
    }
}
