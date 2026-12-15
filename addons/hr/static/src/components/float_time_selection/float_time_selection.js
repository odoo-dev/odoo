import { onWillStart, useProps, proxy, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { usePopover } from "@web/core/popover/popover_hook";
import { FloatTimeSelectionPopover } from "./float_time_selection_popover";

import {
    FloatTimeField,
    floatTimeField,
    floatTimeFieldProps,
} from "@web/views/fields/float_time/float_time_field";
const { DateTime } = luxon;

function floatToHoursMinutes(floatValue) {
    const hours = Math.floor(floatValue);
    const minutes = Math.round((floatValue - hours) * 60);
    return { hours: String(hours).padStart(2, "0"), minutes: String(minutes).padStart(2, "0") };
}

function hoursMinutesToFloat(hours, minutes) {
    return parseInt(hours) + minutes / 60;
}

export class FloatTimeSelectionField extends FloatTimeField {
    static template = "hr.FloatTimeSelectionField";
    props = useProps({
        ...floatTimeFieldProps,
        maxHour: t.number().optional(23),
    });

    setup() {
        super.setup();
        this.popover = usePopover(FloatTimeSelectionPopover, {
            onClose: this.onClose.bind(this),
        });
        this.timeValues = proxy({
            hours: "00",
            minutes: "00",
            floatValue: 0,
        });

        onWillStart(() => {
            const initialValue = this.props.record.data[this.props.name];
            const { hours, minutes } = floatToHoursMinutes(initialValue);
            this.timeValues.hours = hours;
            this.timeValues.minutes = minutes;
            this.timeValues.floatValue = initialValue;
        });
    }

    get formattedValue() {
        const floatValue = this.props.record.data[this.props.name];
        const { hours, minutes } = floatToHoursMinutes(floatValue);

        const nextDay = Number(hours) >= 24;
        const time = DateTime.fromObject(
            { hour: Number(hours) % 24, minute: Number(minutes) },
            { numberingSystem: "latn", zone: "default" }
        ).toFormat("h:mm a");
        return nextDay ? `${time} (${_t("next day")})` : time;
    }

    onCharHoursClick(ev) {
        ev.preventDefault();
        this.popover.open(ev.currentTarget, {
            timeValues: this.timeValues,
            onTimeChange: this.onTimeChange.bind(this),
            maxHour: this.props.maxHour,
        });
        setTimeout(() => {
            this.inputFloatTimeRef()?.focus(); // focus on the input rather than the popover
        }, 0);
    }

    onTimeChange(newTimeValues) {
        this.timeValues.hours = newTimeValues.hours;
        this.timeValues.minutes = newTimeValues.minutes;
        this.timeValues.floatValue = parseInt(newTimeValues.hours) + newTimeValues.minutes / 60;
    }

    handleInputChange() {
        this.popover.close();
        const inputValue = this.inputFloatTimeRef().value;
        const [hours, minutes] = inputValue.split(":").map(Number);
        if (!isNaN(hours) && !isNaN(minutes)) {
            this.timeValues.hours = String(hours).padStart(2, "0");
            this.timeValues.minutes = String(minutes).padStart(2, "0");
            this.timeValues.floatValue = hoursMinutesToFloat(hours, minutes);
        } else {
            const { hours, minutes } = floatToHoursMinutes(parseFloat(inputValue));
            this.timeValues.hours = hours;
            this.timeValues.minutes = minutes;
            this.timeValues.floatValue = parseFloat(inputValue);
        }
    }

    onClose() {
        this.props.record.update({ [this.props.name]: this.timeValues.floatValue });
    }

    setupInputPreview() {
        // no preview: the value is picked through the popover
    }
}

export const charHours = {
    ...floatTimeField,
    component: FloatTimeSelectionField,
    supportedOptions: [
        ...floatTimeField.supportedOptions,
        { label: _t("Maximum hour"), name: "max_hour", type: "integer" },
    ],
    extractProps: ({ options }) => ({
        ...floatTimeField.extractProps({ options }),
        maxHour: Number(options.max_hour ?? 23),
    }),
};

registry.category("fields").add("float_time_selection", charHours);
