import { registry } from "@web/core/registry";
import { FloatTimeField, floatTimeField } from "@web/views/fields/float_time/float_time_field";

export class ResourceFloatTimeField extends FloatTimeField {
    static template = "resource.ResourceFloatTimeField";

    get isNightShift() {
        const { hour_from, hour_to } = this.props.record.data;
        return 0 < hour_to && hour_to < hour_from;
    }
}

registry.category("fields").add("resource_float_time", {
    ...floatTimeField,
    component: ResourceFloatTimeField,
});
