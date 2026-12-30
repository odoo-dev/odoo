import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { formatPercentage } from "../formatters";
import { parsePercentage } from "../parsers";
import { useInputField } from "../input_field_hook";
import { useNumpadDecimal } from "../numpad_decimal_hook";
import { standardFieldProps } from "../standard_field_props";

import { Component, signal, t, useProps } from "@odoo/owl";

export const percentageFieldProps = {
    ...standardFieldProps,
    digits: t.array().optional(),
    noSymbol: t.boolean().optional(),
    humanReadable: t.boolean().optional(false),
    decimals: t.number().optional(0),
    trailingZeros: t.boolean().optional(false),
};

export class PercentageField extends Component {
    static template = "web.PercentageField";
    props = useProps(percentageFieldProps);

    numpadDecimalRef = signal.ref();

    setup() {
        useInputField({
            getValue: () =>
                formatPercentage(this.props.record.data[this.props.name], {
                    digits: this.props.digits,
                    noSymbol: true,
                    field: this.props.record.fields[this.props.name],
                }),
            ref: this.numpadDecimalRef,
            parse: (v) => parsePercentage(v),
        });
        useNumpadDecimal(this.numpadDecimalRef);
    }

    get formattedValue() {
        return formatPercentage(this.props.record.data[this.props.name], {
            digits: this.props.digits,
            noSymbol: this.props.noSymbol,
            humanReadable: this.props.humanReadable,
            decimals: this.props.decimals,
            trailingZeros: this.props.trailingZeros,
            field: this.props.record.fields[this.props.name],
        });
    }
}

export const percentageField = {
    component: PercentageField,
    displayName: _t("Percentage"),
    supportedOptions: [
        {
            label: _t("User-friendly format"),
            name: "human_readable",
            type: "boolean",
            help: _t("Use a human readable format (e.g.: 500G instead of 500,000,000,000)."),
        },
        {
            label: _t("Hide trailing zeros"),
            name: "hide_trailing_zeros",
            type: "boolean",
            default: true,
            help: _t("Hide zeros to the right of the last non-zero digit, e.g. 1.20 becomes 1.2"),
        },
        {
            label: _t("Decimals"),
            name: "decimals",
            type: "number",
            default: 0,
            help: _t("Use it with the 'User-friendly format' option to customize the formatting."),
        },
    ],
    supportedTypes: ["integer", "float"],
    extractProps: ({ attrs, options }) => {
        // Sadly, digits param was available as an option and an attr.
        // The option version could be removed with some xml refactoring.
        let digits;
        if (attrs.digits) {
            digits = JSON.parse(attrs.digits);
        } else if (options.digits) {
            digits = options.digits;
        }

        const noSymbol = options.no_symbol || false;

        return {
            digits,
            noSymbol,
            humanReadable: !!options.human_readable,
            decimals: options.decimals || 0,
            trailingZeros: !(options.hide_trailing_zeros ?? true),
        };
    },
};

registry.category("fields").add("percentage", percentageField);
