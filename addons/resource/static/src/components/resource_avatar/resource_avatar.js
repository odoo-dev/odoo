import { ImageField, imageField } from "@web/views/fields/image/image_field";
import { registry } from "@web/core/registry";
import { computed } from "@odoo/owl";

export class ResourceAvatarField extends ImageField {
    static template = "resource.ResourceAvatarField";

    isUserResource = computed(() => this.props.record.data.resource_type === "user");
}

export const resourceAvatarField = {
    ...imageField,  // includes extractProps, supportedOptions, etc.
    component: ResourceAvatarField,
    fieldDependencies: [
        ...imageField.fieldDependencies,
        { name: "resource_type", type: "selection" },
    ],
};

registry.category("fields").add("resource_avatar", resourceAvatarField);
