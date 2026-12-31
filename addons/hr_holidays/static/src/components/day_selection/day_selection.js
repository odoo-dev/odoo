import { _t } from "@web/core/l10n/translation";

import { registry } from "@web/core/registry";

import { selectionField, SelectionField, selectionFieldProps } from "@web/views/fields/selection/selection_field";
import { t, useProps } from "@odoo/owl"

function how_many_days_in_month(month) {
    switch (month) {
        case "1":
        case "3":
        case "5":
        case "7":
        case "8":
        case "10": 
        case "12": return 31;
        case "4":
        case "6":
        case "9":
        case "11": return 30 ;
        case "2" : return 29 ;
    }
}

export class DaySelection extends SelectionField {

    props = useProps({
        ...selectionFieldProps,
        month_field: t.string()
    })

    get options() {
        let options = super.options
        const month = this.props.record.data[this.props.month_field]
        if (month){    
            const max_day = how_many_days_in_month(month)
            options = options.filter((option) => Number(option[0]) <= max_day)
        }
        return options
    }

}

export const day_selection = {
    ...selectionField,
    component: DaySelection,
    supportedTypes: ["selection"],
    supportedOptions: [
        {
            label: _t("Month"),
            name: "month_field",
            type: "String",
            help: _t("The name of the selection field for the month."),
        },
    ],
    extractProps(options, dynamicInfo) {
        // const props = {
        //     placeholder,
        //     required: dynamicInfo.required,
        //     domain: dynamicInfo.domain,
        //     month_field: options.month_field
        // };
        // if (viewType === "card") {
        //     props.readonly = dynamicInfo.readonly;
        // }
        // return props;

        return {
                ...selectionField.extractProps(options, dynamicInfo),
                month_field: options.options.month_field
            }
    },
}

registry.category("fields").add("day_selection", day_selection)