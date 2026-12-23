import { CalendarSidePanel } from "@web/views/calendar/calendar_side_panel/calendar_side_panel";
import { useService } from "@web/core/utils/hooks";
import { asyncComputed, onWillStart } from "@odoo/owl";

export class TimeOffCalendarSidePanel extends CalendarSidePanel {
    static components = {
        ...CalendarSidePanel.components,
    };
    static template = "hr_holidays.TimeOffCalendarSidePanel";

    setup() {
        super.setup();

        this.orm = useService("orm");
        this.getFormattedDateSpan = function getFormattedDateSpan(start, end) {
            const n = "numeric";
            const s = "short";
            const isSameDay = start.hasSame(end, "days");
            if (isSameDay) {
                return start.toLocaleString({ month: s, day: n, year: n });
            }
            return (
                start.toLocaleString({ month: s, day: n, year: n }) +
                " - " +
                end.toLocaleString({ month: s, day: n, year: n })
            );
        };

        this.currentDateTime = luxon.DateTime.now();

        this.holidays = asyncComputed(() => this.getHolidayData(), { initial: [] });

        onWillStart(() => this.holidays.currentPromise());
    }

    mandatoryDays() {
        return this.props.model.specialDays.mandatoryDays;
    }

    bankHolidays() {
        return this.props.model.specialDays.bankHolidays;
    }

    async getHolidayData() {
        if (!this.uiService.isSmall) {
            return [];
        }
        const promises = [];
        for (const section of this.props.model.filterSections) {
            if (section.fieldName !== "work_entry_type_id") {
                continue;
            }
            promises.push(
                this.orm.call("hr.work.entry.type", "get_allocation_data_request", [], {
                    context: { from_dashboard: true },
                })
            );
        }
        const filterData = {};
        const [data] = await Promise.all(promises);
        if (!Array.isArray(data)) {
            return [];
        }
        data.forEach((leave) => {
            filterData[leave[3]] = leave;
        });
        return Object.values(filterData);
    }
}
