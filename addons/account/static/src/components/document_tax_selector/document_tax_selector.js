import { Component, onPatched, proxy, signal, useListener, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/**
 * Badge applying a tax on most of the lines of a business document at once. Clicking it reveals a
 * many2one-like autocomplete to select the tax; its cross removes the tax.
 * The record must have the 'document_tax_domain' and 'document_tax_id' fields and the 'apply_document_tax'
 * method, see account.document.tax.mixin._get_document_tax_domain.
 */
export class DocumentTaxSelector extends Component {
    static template = "account.DocumentTaxSelector";
    static components = { Many2XAutocomplete };

    props = useProps(standardWidgetProps);
    rootRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ editing: false });
        useListener(window, "pointerdown", this.onWindowPointerDown.bind(this), { capture: true });
        // The autocomplete stays mounted while hidden (it owns the "Search more..." dialog): focus it once shown.
        onPatched(() => {
            if (this.focusInput) {
                this.focusInput = false;
                const input = this.rootRef()?.querySelector(".o-autocomplete--input");
                input?.focus();
                input?.click();
            }
        });
    }

    get tax() {
        return this.props.record.data.document_tax_id;
    }

    get label() {
        return this.tax ? this.tax.display_name : _t("Add Tax");
    }

    get autocompleteProps() {
        return {
            activeActions: {},
            fieldString: _t("Tax"),
            getDomain: () => this.props.record.data.document_tax_domain,
            placeholder: this.tax ? this.tax.display_name : _t("Search a tax..."),
            resModel: "account.tax",
            update: (records) => records?.[0] && this.applyTax(records[0].id),
            value: "",
        };
    }

    startEdition() {
        this.focusInput = true;
        this.state.editing = true;
    }

    onWindowPointerDown(ev) {
        // Like the autocomplete dropdown, leave the edition when clicking elsewhere. A focusout can't be used as
        // clicking an option of the dropdown blurs the input before selecting it.
        if (this.state.editing && !this.rootRef()?.contains(ev.target)) {
            this.state.editing = false;
        }
    }

    onKeydown(ev) {
        if (["Escape", "Tab"].includes(ev.key)) {
            this.state.editing = false;
        }
    }

    async applyTax(taxId) {
        this.state.editing = false;
        const record = this.props.record;
        if (taxId === (this.tax?.id || false) || !(await record.save())) {
            return;
        }
        await this.orm.call(record.resModel, "apply_document_tax", [record.resId, taxId]);
        await record.load();
    }
}

export const documentTaxSelector = {
    component: DocumentTaxSelector,
    fieldDependencies: [
        { name: "document_tax_domain", type: "json" },
        { name: "document_tax_id", type: "many2one", relation: "account.tax" },
    ],
};

registry.category("view_widgets").add("document_tax_selector", documentTaxSelector);
