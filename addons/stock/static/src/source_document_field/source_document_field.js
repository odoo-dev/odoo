import { Component, signal, t, useProps } from "@odoo/owl";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const SUGGESTION_LIMIT = 8;

/**
 * Source document of a transfer, edited like the description of a sales order line: what
 * is typed is matched against the documents a transfer can come from (e.g. sales orders and
 * purchase orders), and picking a suggestion sets that document, which then shows as a
 * link. What matches nothing is kept as free text in the field of the widget (the
 * transfer's `origin`).
 *
 * The documents are many2one fields of the record, listed in the `document_fields`
 * attribute, e.g. `document_fields="sale_id,purchase_id"`; they must be in the view.
 * Setting or removing a document saves the record: the server then ties the transfer to it
 * (e.g. adds the lines of the sales order still to deliver), and the save reloads its lines.
 */
export class SourceDocumentField extends Component {
    static template = "stock.SourceDocumentField";
    static components = { AutoComplete };
    props = useProps({
        ...standardFieldProps,
        documentFields: t.array(t.string()),
        placeholder: t.string().optional(""),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.inputRef = signal.ref();
    }

    /**
     * The documents set on the record, as a list of { fieldName, resModel, id, displayName }.
     */
    documents() {
        const documents = [];
        for (const fieldName of this.props.documentFields) {
            const value = this.props.record.data[fieldName];
            if (value) {
                documents.push({
                    fieldName,
                    resModel: this.props.record.fields[fieldName].relation,
                    id: value.id,
                    displayName: value.display_name,
                });
            }
        }
        return documents;
    }

    description() {
        return this.props.record.data[this.props.name] || "";
    }

    /**
     * The free text, unless it only names the documents (e.g. "S00012" next to the S00012
     * link of a transfer created by a sales order): the links already show it.
     */
    visibleDescription() {
        const description = this.description();
        const documentNames = this.documents().map((document) => document.displayName);
        if (!documentNames.length) {
            return description;
        }
        const isShownByDocuments = description
            .split(",")
            .every((part) => documentNames.includes(part.trim()));
        return isShownByDocuments ? "" : description;
    }

    sources() {
        return this.props.documentFields.map((fieldName) => ({
            options: (request) => this.loadSuggestions(fieldName, request),
            placeholder: _t("Searching..."),
        }));
    }

    async loadSuggestions(fieldName, request) {
        if (!request) {
            return [];
        }
        const field = this.props.record.fields[fieldName];
        const currentId = this.props.record.data[fieldName]?.id;
        const suggestions = await this.orm.call(field.relation, "name_search", [], {
            name: request,
            domain: currentId ? [["id", "!=", currentId]] : [],
            limit: SUGGESTION_LIMIT,
        });
        if (!suggestions.length) {
            return [];
        }
        const options = [
            { label: field.string, cssClass: "o_stock_source_document_group small text-muted" },
        ];
        for (const [id, name] of suggestions) {
            options.push({
                label: name,
                onSelect: () => this.setDocument(fieldName, { id, display_name: name }),
            });
        }
        return options;
    }

    async setDocument(fieldName, value) {
        await this.props.record.update({ [fieldName]: value });
        await this.props.record.save();
    }

    onDescriptionChange({ inputValue, isOptionSelected }) {
        if (isOptionSelected) {
            return;
        }
        this.props.record.update({ [this.props.name]: inputValue.trim() });
    }

    async openDocument(document) {
        if (!(await this.props.record.save())) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: document.resModel,
            res_id: document.id,
            views: [[false, "form"]],
        });
    }
}

export const sourceDocumentField = {
    component: SourceDocumentField,
    displayName: _t("Source Document"),
    supportedTypes: ["char"],
    extractProps: ({ attrs, placeholder }) => ({
        documentFields: (attrs.document_fields || "")
            .split(",")
            .map((fieldName) => fieldName.trim())
            .filter(Boolean),
        placeholder,
    }),
};

registry.category("fields").add("stock_source_document", sourceDocumentField);
