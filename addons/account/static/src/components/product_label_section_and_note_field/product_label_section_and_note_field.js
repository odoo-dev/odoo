import { _t } from "@web/core/l10n/translation";
import { buildM2OFieldDescription, extractM2OFieldProps, m2oSupportedOptions } from "@web/views/fields/many2one/many2one_field";
import { registry } from "@web/core/registry";
import { ProductNameAndDescriptionField } from "@product/product_name_and_description/product_name_and_description";

export class ProductLabelSectionAndNoteField extends ProductNameAndDescriptionField {
    static template = "account.ProductLabelSectionAndNoteField";
    static props = {
        ...super.props,
        show_label_warning: { type: Boolean, optional: true, default: false },
    };

    static descriptionColumn = "name";

    get sectionAndNoteClasses() {
        return {
            "fw-bolder": this.isSection,
            "fw-bold": this.isSubSection,
            "fst-italic": this.isNote(),
            "text-warning": this.shouldShowWarning(),
        };
    }

    get labelIsReadonly() {
        return (
            !this.props.record.isInEdition
            || (
                this.props.readonly
                && this.isProductClickable
                && (["cancel", "posted"].includes(this.props.record.evalContext.parent.state)
                || this.props.record.evalContext.parent.locked)
            )
        )
    }

    get isSection() {
        return this.props.record.data.display_type === "line_section";
    }

    get isSubSection() {
        return this.props.record.data.display_type === "line_subsection";
    }

    get isSectionOrSubSection() {
        return this.isSection || this.isSubSection;
    }

    isNote(record = null) {
        record = record || this.props.record;
        return record.data.display_type === "line_note";
    }

    /**
     * Product name in the partner's language (and with the vendor's product name on purchase
     * lines), as the description starts with. Only available when the view loads
     * `translated_product_name`, otherwise fall back on the product's display name.
     */
    get translatedProductName() {
        return this.props.record.data.translated_product_name || this.productName;
    }

    /**
     * Product name the description starts with, hidden from the label input and added back
     * when the label is edited.
     */
    get descriptionProductName() {
        const description = this.props.record.data[this.descriptionColumn] || "";
        return [this.translatedProductName, this.productName].find(
            (name) => name && description.startsWith(name)
        );
    }

    get label() {
        const description = this.props.record.data[this.descriptionColumn] || "";
        const productName = this.descriptionProductName;
        return (productName ? description.slice(productName.length) : description).trim();
    }

    parseLabel(value) {
        const description = this.props.record.data[this.descriptionColumn] || "";
        if (!value) {
            return this.descriptionProductName || this.translatedProductName || "";
        }
        // Keep the description as typed when it was fully shown in the label input
        const productName = description ? this.descriptionProductName : this.translatedProductName;
        return productName ? productName.concat("\n", value) : value;
    }

    shouldShowWarning() {
        return (
            !this.productName &&
            this.props.show_label_warning &&
            !this.isSectionOrSubSection &&
            !this.isNote()
        );
    }
}

export const productLabelSectionAndNoteField = {
    ...buildM2OFieldDescription(ProductLabelSectionAndNoteField),
    listViewWidth: [240, 400],
    supportedOptions: [
        ...m2oSupportedOptions,
        {
            label: _t("Show Label Warning"),
            name: "show_label_warning",
            type: "boolean",
            default: false
        },
    ],
    extractProps({ options }) {
        const props = extractM2OFieldProps(...arguments);
        props.show_label_warning = options.show_label_warning;
        return props;
    },
};
registry
    .category("fields")
    .add("product_label_section_and_note_field", productLabelSectionAndNoteField);
