import { Component, signal, t, useProps } from "@odoo/owl";

import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { today } from "@web/core/l10n/dates";

const { DateTime } = luxon;

/**
 * Date picker to select the period of a message search. The selection is only
 * given to `onApply` when confirmed: closing the picker discards it.
 */
export class MessageSearchDatePicker extends Component {
    static components = { DateTimePicker };
    static template = "mail.MessageSearchDatePicker";

    /** Bound of the period (0: start, 1: end) set by the next selected day. */
    focusedDateIndex = signal(0);
    isRange = signal(true);
    props = useProps({
        close: t.function([]),
        dateRange: t
            .object({ from: t.instanceOf(DateTime), to: t.instanceOf(DateTime) })
            .optional(),
        /** Called with the selected period, or without argument to remove it. */
        onApply: t.function(),
    });
    /** @type {import("@odoo/owl").Signal<[luxon.DateTime, luxon.DateTime]>} */
    value = signal(
        this.props.dateRange
            ? [this.props.dateRange.from, this.props.dateRange.to]
            : [today(), today().endOf("day")]
    );

    apply() {
        this.props.onApply({
            from: DateTime.min(...this.value()).startOf("minute"),
            to: DateTime.max(...this.value()).endOf("minute"),
        });
        this.props.close();
    }

    clear() {
        this.props.onApply();
        this.props.close();
    }

    /**
     * @param {luxon.DateTime | [luxon.DateTime, luxon.DateTime]} value single day when not a range
     * @param {"date" | "time"} unit
     */
    onSelect(value, unit) {
        if (!this.isRange()) {
            this.selectDay(value);
            return;
        }
        if (unit === "date") {
            const isNewRange = this.focusedDateIndex() === 0 || value[1] < value[0].startOf("day");
            if (isNewRange) {
                const { year, month, day } = value[this.focusedDateIndex()];
                value = value.map((date) => date.set({ year, month, day }));
            }
            this.focusedDateIndex.set(isNewRange ? 1 : 0);
        }
        this.value.set(value);
    }

    /** @param {luxon.DateTime} day */
    selectDay(day) {
        this.value.set([day.startOf("day"), day.endOf("day")]);
    }

    toggleRange() {
        this.isRange.set(!this.isRange());
        this.focusedDateIndex.set(0);
        if (!this.isRange()) {
            this.selectDay(this.value()[0]);
        }
    }
}
