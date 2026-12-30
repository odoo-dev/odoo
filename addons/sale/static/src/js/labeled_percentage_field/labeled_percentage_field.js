import { registry } from "@web/core/registry";
import { getShortLabel } from "../labeled_field_short_labels";
import {
    PercentageField,
    percentageField,
    percentageFieldProps,
} from "@web/views/fields/percentage/percentage_field";
import { t, useProps } from "@odoo/owl";

export class LabeledPercentageField extends PercentageField {
    static template = "sale.LabeledPercentageField";
    props = useProps({
        ...percentageFieldProps,
        label: t.string(),
    });
}

export const labeledPercentageField = {
    ...percentageField,
    component: LabeledPercentageField,
    extractProps(fieldInfo, dynamicInfo) {
        const props = percentageField.extractProps(fieldInfo, dynamicInfo);
        props.label = getShortLabel(fieldInfo.name) ?? fieldInfo.string;
        return props;
    },
};

registry.category("fields").add("labeled_percentage_field", labeledPercentageField);
