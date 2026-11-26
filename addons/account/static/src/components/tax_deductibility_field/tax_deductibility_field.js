import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { usePopover } from "@web/core/popover/popover_hook";
import { formatPercentage } from "@web/views/fields/formatters";
import { PercentageField, percentageField } from "@web/views/fields/percentage/percentage_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { t, useProps } from "@odoo/owl";
import { TaxDeductibilityPopover } from "./tax_deductibility_popover";

/**
 * Percentage displayed under the taxes of a line, prefixed by a "Deductibility" label. The general deduction prorata
 * of the company is left aside, not to clutter every line: clicking the label explains where the deductibility comes
 * from, including that prorata.
 */
export class TaxDeductibilityField extends PercentageField {
    static template = "account.TaxDeductibilityField";
    props = useProps({
        ...standardFieldProps,
        digits: t.array().optional(),
        noSymbol: t.boolean().optional(),
        hideLabel: t.boolean().optional(),
    });

    setup() {
        super.setup();
        this.popover = usePopover(TaxDeductibilityPopover, { animation: false });
    }

    get details() {
        return this.props.record.data.tax_deductibility_details || null;
    }

    get isManual() {
        return Boolean(this.details?.is_manual);
    }

    get manualTitle() {
        return _t("Set manually (default: %s)", formatPercentage(this.details?.default ?? 1, { digits: [16, 2] }));
    }

    onClickExplain(ev) {
        if (!this.details) {
            return;
        }
        if (this.popover.isOpen()) {
            this.popover.close();
            return;
        }
        this.popover.open(ev.currentTarget, {
            details: this.details,
            close: () => this.popover.close(),
        });
    }
}

export const taxDeductibilityField = {
    ...percentageField,
    component: TaxDeductibilityField,
    extractProps: (fieldInfo, dynamicInfo) => ({
        ...percentageField.extractProps(fieldInfo, dynamicInfo),
        hideLabel: Boolean(fieldInfo.options.hide_label),
    }),
    fieldDependencies: [{ name: "tax_deductibility_details", type: "json" }],
};

registry.category("fields").add("tax_deductibility", taxDeductibilityField);
