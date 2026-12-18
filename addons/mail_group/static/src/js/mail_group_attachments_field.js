import { generateMissingAttachmentThumbnails } from "@mail/core/common/attachment_thumbnail";
import { useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import {
    Many2ManyBinaryField,
    many2ManyBinaryField,
} from "@web/views/fields/many2many_binary/many2many_binary_field";

/**
 * Render the missing thumbnails of the attachments of a message, so that they
 * are previewed in the archives of the group.
 */
export class MailGroupAttachmentsField extends Many2ManyBinaryField {
    setup() {
        super.setup();
        // after each render, e.g. on upload (each attachment is processed once per page)
        useEffect(() => {
            if (!this.props.readonly) {
                generateMissingAttachmentThumbnails(this.files);
            }
        });
    }
}

registry.category("fields").add("mail_group_attachments", {
    ...many2ManyBinaryField,
    component: MailGroupAttachmentsField,
    relatedFields: [
        ...many2ManyBinaryField.relatedFields,
        { name: "has_thumbnail", type: "boolean" },
    ],
});
