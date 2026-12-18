import { AttachmentPreviewMixin } from "@mail/core/common/attachment_preview_mixin";
import { generateAttachmentThumbnail } from "@mail/core/common/attachment_thumbnail";
import { fields, Record } from "@mail/model/export";

import { _t } from "@web/core/l10n/translation";

export class Attachment extends AttachmentPreviewMixin(Record) {
    static _name = "ir.attachment";
    setup() {
        super.setup(...arguments);
        this.onChange(
            () => [this.extension, this.name],
            function onChangeName(extension, name) {
                if (!extension && name) {
                    this.extension = name.split(".").pop();
                }
            },
            { immediate: true }
        );
        this.onChange(
            () => [this.has_thumbnail],
            function onChangeHasThumbnail(hasThumbnail) {
                if (
                    (this.isPdf || this.isVideo) &&
                    !hasThumbnail &&
                    (this.ownership_token ||
                        // If related to a record, must have write access to it
                        ((!this.thread || this.thread.hasWriteAccess) &&
                            this.store.self_user?.share === false))
                ) {
                    this.setThumbnail();
                }
            },
            // Only when has_thumbnail is written: attachments inserted without it,
            // such as uploads in progress, have no thumbnail state to act on.
            { immediate: true, initialRun: false }
        );
    }

    composer = fields.One("Composer", { inverse: "attachments" });
    thread = fields.One("mail.thread", { inverse: "attachments" });
    /** @type {number} */
    file_size;
    /** @type {string} */
    raw_access_token;
    res_name;
    /** @type {string} */
    res_model;
    message_ids = fields.Many("mail.message", { inverse: "attachment_ids" });
    /** @type {string} */
    ownership_token;
    create_date = fields.Datetime();
    get gifPaused() {
        return this.thread ? !this.thread.isFocused : !this.composer?.isFocused;
    }

    get isDeletable() {
        if (this.message_ids.length && this.store.self_user?.share !== false) {
            return this.message_ids.some((m) => m.editable);
        }
        if (this.thread?.hasWriteAccess === false) {
            return Boolean(this.ownership_token);
        }
        return true;
    }

    get monthYear() {
        if (!this.create_date) {
            return undefined;
        }
        return `${this.create_date.monthLong}, ${this.create_date.year}`;
    }

    get uploading() {
        return this.id < 0;
    }

    /** Remove the given attachment globally. */
    delete() {
        if (this.tmpUrl) {
            URL.revokeObjectURL(this.tmpUrl);
        }
        super.delete();
    }

    /**
     * Delete the given attachment on the server as well as removing it
     * globally.
     */
    async remove() {
        await this.store.removeAttachments([this]);
    }

    get previewName() {
        return this.voice ? _t("Voice Message") : this.name || "";
    }

    setThumbnail() {
        return generateAttachmentThumbnail(this, {
            ownershipToken: this.ownership_token,
            rawAccessToken: this.raw_access_token,
        });
    }
}

Attachment.register();
