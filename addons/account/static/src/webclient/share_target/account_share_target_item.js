import { ShareTargetItem } from "@web/webclient/share_target/share_target_item";
import { AbstractDocumentFileUploader } from "@account/components/document_file_uploader/document_file_uploader";
import { registry } from "@web/core/registry";
import { computed, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class AccountShareTargetItem extends AbstractDocumentFileUploader(ShareTargetItem) {
    static template = "account.ShareTargetItem";
    static name = _t("Bill");
    static sequence = 2;

    journalsDomain = [["type", "=", "purchase"]];
    journals = signal([]);
    selectedJournal = signal(false);
    hasMultiJournals = computed(() => this.journals().length > 1);

    journalRecordProps = computed(() => ({
        mode: "readonly",
        values: { journal: this.selectedJournal() },
        fieldNames: ["journal"],
        fields: {
            journal: {
                name: "journal",
                type: "many2one",
                relation: this.getResModel(),
                domain: this.journalsDomain,
            },
        },
        hooks: {
            onRecordChanged: (record) => {
                this.selectedJournal.set(record.data.journal);
            },
        },
    }));

    async update() {
        const { records } = await this.keepLast.add(
            this.orm.webSearchRead(this.modelName(), this.journalsDomain, {
                specification: { id: {}, display_name: {} },
                context: this.context(),
            })
        );
        this.journals.set(records);
        this.selectedJournal.set(records[0] || false);
    }

    getResModel() {
        return this.modelName();
    }

    modelName() {
        return "account.journal";
    }

    async process() {
        const attachments = await this.uploadAttachments();
        this.attachmentIdsToProcess = attachments.map(a => a.id);
        await this.onUploadComplete();
    }

    // Read by the onUploadComplete of AbstractDocumentFileUploader, which still uses getters
    get onUploadCompleteContext() {
        return {
            ...this.context(),
            default_move_type: "in_invoice",
            default_journal_id: this.selectedJournal().id ?? false,
        };
    }
}

registry
    .category("share_target_items")
    .add(AccountShareTargetItem.template, AccountShareTargetItem);
