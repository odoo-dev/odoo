import { Gif } from "@mail/core/common/gif";

import { Component, t, useProps } from "@odoo/owl";
import { url } from "@web/core/utils/urls";

/**
 * Inner preview of an attachment: the image itself, or a card with the
 * thumbnail (PDF, video), the text excerpt or the mimetype icon. Independent
 * of the mail store, so that portal pages can use it too.
 *
 * Its templates (and `mail.AttachmentPreview.info`, `mail.Gif`) are compiled
 * early by portal pages: do not extend them from a lazily loaded bundle, such
 * an extension would be silently ignored. Customize from the parent instead.
 */
export class AttachmentPreview extends Component {
    static components = { Gif };
    static template = "mail.AttachmentPreview";

    props = useProps({
        /** any `AttachmentPreviewMixin` object, e.g. a store `ir.attachment` */
        attachment: t.object(),
        /** extra classes of the image */
        imgClass: t.string().optional(""),
        onImageLoaded: t.function().optional(),
        paused: t.boolean().optional(),
        /** `info`: bottom bar of the card, e.g. `mail.AttachmentPreview.info` */
        slots: t.object().optional(),
    });

    get imageUrl() {
        const attachment = this.props.attachment;
        if (attachment.uploading && attachment.tmpUrl) {
            return attachment.tmpUrl;
        }
        return url(attachment.urlRoute, attachment.urlQueryParams);
    }

    get imageClass() {
        return `o-mail-AttachmentImage img img-fluid w-100 rounded-3 ${this.props.imgClass}`;
    }
}
