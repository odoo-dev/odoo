import { AttachmentPreview } from "@mail/core/common/attachment_preview";
import { AttachmentPreviewMixin } from "@mail/core/common/attachment_preview_mixin";

import { Component, t, useProps } from "@odoo/owl";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_plugin";
import { registry } from "@web/core/registry";

/** Attachment previewed on portal pages, built from the values sent by the server. */
export class PortalAttachment extends AttachmentPreviewMixin(Object) {}

/**
 * Read-only list of attachments previewed as in the chatter, opening the file
 * viewer on click. Mounted from the `portal.attachment_list` QWeb template.
 */
export class PortalAttachmentList extends Component {
    static components = { AttachmentPreview };
    static template = "portal.AttachmentList";

    props = useProps({
        /** values of `ir.attachment._portal_get_attachment_list_values()` */
        attachments: t.array(t.object()),
    });

    setup() {
        this.attachments = this.props.attachments.map((values) =>
            Object.assign(new PortalAttachment(), values)
        );
        this.fileViewer = useFileViewer();
    }

    /** @param {PortalAttachment} attachment */
    onClickAttachment(attachment) {
        this.fileViewer.open(attachment, this.attachments);
    }
}

registry.category("public_components").add("portal.attachment_list", PortalAttachmentList);
