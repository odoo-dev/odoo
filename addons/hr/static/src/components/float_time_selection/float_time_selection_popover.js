import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { range } from "@web/core/utils/numbers";

const MINUTES = range(60).map((minute) => [minute, String(minute || 0).padStart(2, "0")]);

export class FloatTimeSelectionPopover extends Component {
    static template = "hr.FloatTimeSelectionPopover";

    props = useProps({
        close: t.function(),
        onTimeChange: t.function(),
        maxHour: t.number().optional(23),
        timeValues: t.object({
            hours: t.string(),
            minutes: t.string(),
            floatValue: t.number(),
        }),
    });

    setup() {
        this.availableHours = range(this.props.maxHour + 1).map((hour) => [
            hour,
            hour >= 24 ? `${hour % 24} (${_t("next day")})` : String(hour),
        ]);
        this.availableMinutes = MINUTES;
        this.state = proxy({
            selectedHours: this.props.timeValues.hours,
            selectedMinutes: this.props.timeValues.minutes,
        });
    }

    onTimeChange() {
        this.props.onTimeChange({
            hours: this.state.selectedHours,
            minutes: this.state.selectedMinutes,
        });
    }
}
