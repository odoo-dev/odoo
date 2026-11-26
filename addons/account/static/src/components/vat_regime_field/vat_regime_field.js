import { registry } from "@web/core/registry";
import { Field } from "@web/views/fields/field";
import { RadioField, radioField } from "@web/views/fields/radio/radio_field";

/**
 * VAT regime of the company, the general deduction prorata being set next to the "Partially Subject" option when
 * selected.
 */
export class VatRegimeField extends RadioField {
    static template = "account.VatRegimeField";
    static components = { ...RadioField.components, Field };
}

registry.category("fields").add("vat_regime", {
    ...radioField,
    component: VatRegimeField,
});
