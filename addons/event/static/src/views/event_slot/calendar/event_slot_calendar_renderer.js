import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import {
    CalendarYearRenderer,
    calendarYearRendererProps,
} from "@web/views/calendar/calendar_year/calendar_year_renderer";
import { makeDraggableHook } from "@web/core/utils/draggable_hook_builder_owl";
import { useBus } from "@web/core/utils/hooks";
import { closest } from "@web/core/utils/ui";
import { useCallbackRecorder } from "@web/search/action_hook";
import { t, useListener, useProps } from "@odoo/owl";

const { DateTime } = luxon;

const DAY_SELECTOR = ".o_calendar_day[data-date]";
const HIGHLIGHT_CLASS = "o-highlight";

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
            return { startDate: current.startDate, endDate: date };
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

    setup() {
        super.setup();
        // Executed after the listener of the parent, which scrolls to the hour of the user timezone.
        useBus(this.props.model.bus, "SCROLL_TO_CURRENT_HOUR", () =>
            this.fc().scrollToTime(`${Math.max(this.props.model.now.hour - 2, 0)}:00:00`)
        );
    }

    /**
     * @override
     */
    get options() {
        return {
            ...super.options,
            // Slots always have a start and end hour.
            allDaySlot: false,
            // Slots are displayed in the event timezone, so should be the current time.
            now: () => this.props.model.now.toJSDate(),
        };
    }

    /**
     * @override
     * Slots are past according to the current time in the event timezone.
     */
    eventClassNames(info) {
        const classNames = super.eventClassNames(info).filter((name) => name !== "o_past_event");
        const record = this.props.model.records[info.event.id];
        if (record && this.props.model.now >= record.end) {
            classNames.push("o_past_event");
        }
        return classNames;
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
        cleanSquareSelection: t.function(),
        onSquareSelection: t.function(),
    });

    setup() {
        super.setup();
        this.selectedDates = new Set();
        this.lastClickedDate = null;
        useCallbackRecorder(this.props.callbackRecorder, () => {
            this.lastClickedDate = null;
            this.highlightDates(new Set());
        });

        // Dates to keep selected while dragging.
        let initialDates = [];
        let hasDragged = false;
        useListener(this.fcRef, "pointerdown", (ev) => {
            hasDragged = false;
            initialDates = ev.ctrlKey ? [...this.selectedDates] : [];
        });
        useDayRangeSelection({
            enable: () => this.canSelectDays,
            ref: this.fcRef,
            elements: DAY_SELECTOR,
            edgeScrolling: { speed: 40, threshold: 150 },
            onDrag: ({ startDate, endDate }) => {
                hasDragged = true;
                this.selectDates([...initialDates, ...this.getDatesBetween(startDate, endDate)]);
                this.lastClickedDate = null;
            },
        });
        // The full calendar library doesn't detect the clicks on draggable days.
        useListener(this.fcRef, "click", (ev) => {
            // Dragging within a single day ends with a click on it.
            if (!hasDragged) {
                this.onDayClick(ev);
            }
        });
    }

    get canSelectDays() {
        const { canCreate, hasMultiCreate } = this.props.model;
        return !this.props.isDisabled && canCreate && hasMultiCreate;
    }

    get dayCells() {
        return [...(this.fcRef()?.querySelectorAll(DAY_SELECTOR) || [])];
    }

    /**
     * @override
     * Replaced by the selection over multiple months.
     */
    get interactiveOptions() {
        return { ...super.interactiveOptions, selectable: false };
    }

    /**
     * @param {string} date1 in ISO format
     * @param {string} date2 in ISO format, possibly before date1
     * @returns {string[]} displayed dates between the given ones, both included
     */
    getDatesBetween(date1, date2) {
        const [start, end] = [date1, date2].sort();
        return this.dayCells
            .map((cell) => cell.dataset.date)
            .filter((date) => start <= date && date <= end);
    }

    /**
     * @param {Set<string>} dates in ISO format
     */
    highlightDates(dates) {
        this.selectedDates = dates;
        for (const cell of this.dayCells) {
            cell.classList.toggle(HIGHLIGHT_CLASS, dates.has(cell.dataset.date));
        }
    }

    /**
     * Use the multi create feature on the given dates.
     *
     * @param {Iterable<string>} dates in ISO format
     */
    selectDates(dates) {
        this.popover.close();
        this.highlightDates(new Set(dates));
        if (this.selectedDates.size) {
            this.props.onSquareSelection(
                this.dayCells.filter((cell) => this.selectedDates.has(cell.dataset.date))
            );
        } else {
            this.props.cleanSquareSelection();
        }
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
     * Clicking on a day selects it, as in the month scale: "Control" adds it to (or removes it
     * from) the selection, and "Shift" selects all the days since the last clicked one.
     * Without these keys, clicking on a day with slots displays them instead.
     */
    onDayClick(ev) {
        const dayEl = this.canSelectDays && ev.target.closest(DAY_SELECTOR);
        if (!dayEl) {
            return;
        }
        const { date } = dayEl.dataset;
        if (ev.shiftKey && this.lastClickedDate) {
            this.selectDates(this.getDatesBetween(this.lastClickedDate, date));
            return;
        }
        const hasSlots = Object.values(this.props.model.records).some(
            (record) => record.start.toISODate() === date
        );
        if (hasSlots && !ev.ctrlKey && !ev.shiftKey) {
            this.props.cleanSquareSelection();
            this.onDateClick({ dateStr: date, dayEl });
            return;
        }
        const dates = new Set([date]);
        this.selectDates(ev.ctrlKey ? this.selectedDates.symmetricDifference(dates) : dates);
        this.lastClickedDate = date;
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
            props.cleanSquareSelection = this.props.cleanSquareSelection;
            props.onSquareSelection = this.props.onSquareSelection;
        }
        return props;
    }
}
