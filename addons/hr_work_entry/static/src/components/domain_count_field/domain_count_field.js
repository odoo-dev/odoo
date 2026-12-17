import { registry } from "@web/core/registry";
import { DomainCompanyField } from "@hr_work_entry/components/domain_company_field/domain_company_field";

export class DomainCountField extends DomainCompanyField {
    static template = "hr_work_entry.DomainCountField";
}

registry.category("fields").add("domain_count", {
    component: DomainCountField,
    supportedTypes: ["char", "text"],
    isEmpty: () => false,
    extractProps({ options }, dynamicInfo) {
        return {
            resModel: options.model,
            context: dynamicInfo.context,
        };
    },
});
