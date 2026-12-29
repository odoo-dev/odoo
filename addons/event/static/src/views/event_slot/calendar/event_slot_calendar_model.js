import { CalendarModel } from "@web/views/calendar/calendar_model";
import { deserializeDateTime, serializeDate } from "@web/core/l10n/dates";

const { DateTime } = luxon;

/**
 * Slots are created differently depending on the screen size.
 * Desktop: "New" button, multi create feature (month and year scales)
 * or quick create dialog (day and week scales).
 * Mobile: "New" button or quick create dialog.
 */
export class EventSlotCalendarModel extends CalendarModel {

    setup(params, services) {
        super.setup(...arguments);
        this.orm = services.orm;
    }

    /**
     * @override
     * Saves the event's time range and timezone to the model data.
     * The time range is converted to the event's timezone to correctly represent them on the calendar.
     * Fetches from db instead of using context to always ensure up-to-date values.
     */
    async load(params = {}) {
        const eventId = params.context?.default_event_id;
        const eventVals = eventId && this.orm.read(
            "event.event",
            [eventId],
            ["date_begin", "date_end", "date_tz"],
        );
        const res = await super.load(...arguments);
        if (eventId) {
            // Removing the timezone info to prevent any implicit
            // time conversion when comparing with other datetimes.
            const [{ date_begin: start, date_end: end, date_tz: tz }] = await eventVals;
            this.data.event = {
                id: eventId,
                start: deserializeDateTime(start, {tz: tz}).setZone(undefined, { keepLocalTime: true }),
                end: deserializeDateTime(end, {tz: tz}).setZone(undefined, { keepLocalTime: true }),
                tz,
            };
        }
        return res;
    }

    /**
     * @override
     * Days can also be selected in the year scale to create multiple slots at once.
     */
    get hasMultiCreate() {
        return (
            !!this.meta.multiCreateView &&
            !this.uiService.isSmall &&
            ["month", "year"].includes(this.meta.scale)
        );
    }

    /**
     * Current time in the event timezone, expressed in the 'local' tz as the slots
     * (cf 'normalizeRecord') to be comparable with them.
     */
    get now() {
        const tz = this.data.event?.tz;
        const now = DateTime.now();
        return tz ? now.setZone(tz).setZone("local", { keepLocalTime: true }) : now;
    }

    /**
     * @override
     * Slots are displayed in the event timezone, in which their date is expressed: comparing their
     * datetimes to the range, in the user timezone, would miss some slots close to midnight.
     */
    computeRangeDomain({ range }) {
        return [
            ["date", ">=", serializeDate(range.start)],
            ["date", "<=", serializeDate(range.end)],
        ];
    }

    /**
     * @override
     * Set slot date and hours from selected datetimes.
     */
    buildRawRecord(partialRecord, options = {}) {
        const rawRecord = super.buildRawRecord(partialRecord, options);
        rawRecord["date"] = serializeDate(partialRecord.start);
        let { start, end } = partialRecord;
        if (partialRecord.isAllDay) {
            // Only a day was selected (e.g. by clicking on a day header):
            // use the same default hours as the multi create feature.
            start = start.set({ hour: 12, minute: 0 });
            end = null;
        }
        // There is no 'end' when clicking on a time instead of selecting a time range.
        end ||= start.plus({ hours: 1 });
        if (!end.hasSame(start, "day")) {
            // A slot has to end on the day it starts, at 23:59 at the latest.
            end = start.endOf("day");
        }
        rawRecord["start_hour"] = start.hour + start.minute / 60;
        rawRecord["end_hour"] = end.hour + end.minute / 60;
        return rawRecord;
    }

    /**
     * @override
     * Save selected date and hours in context defaults for the quick create form dialog.
     *
     * Not needed for the desktop multi create feature (month and year scales) as it
     * is directly saving the raw records with the values returned from 'buildRawRecord'.
     */
    makeContextDefaults(rawRecord) {
        const context = super.makeContextDefaults(rawRecord);
        context["default_date"] = rawRecord["date"];
        context["default_start_hour"] = rawRecord["start_hour"];
        context["default_end_hour"] = rawRecord["end_hour"];
        return context;
    }

    /**
     * @override
     * Instead of the local tz, express the times in the related event tz or fallback on utc.
     *
     * After conversion to event tz, changing the 'zone' param back to local without changing
     * the already converted datetimes. This is to make sure the calendar renders records correctly
     * as it always expects datetimes expressed in the 'local' tz.
     */
    normalizeRecord(rawRecord) {
        const normalizedRecord = super.normalizeRecord(rawRecord);
        const tz = rawRecord.date_tz || 'utc';
        normalizedRecord.start = normalizedRecord.start.setZone(tz).setZone('local', {keepLocalTime: true});
        normalizedRecord.end = normalizedRecord.end.setZone(tz).setZone('local', {keepLocalTime: true});
        // Always display the slot time
        normalizedRecord.isTimeHidden = false;
        return normalizedRecord;
    }

}
