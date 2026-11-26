import { FileModelMixin } from "@web/core/file_viewer/file_model";
import { imageUrl, url } from "@web/core/utils/urls";

/**
 * Data and URLs needed to preview an attachment (see `AttachmentPreview`),
 * without depending on the mail store. Applied by the store `ir.attachment`
 * model (`AttachmentPreviewMixin(Record)`) and by plain objects outside of the
 * store, e.g. `PortalAttachment` (`AttachmentPreviewMixin(Object)`).
 *
 * @template {new (...args: any[]) => any} T
 * @param {T} T
 */
export const AttachmentPreviewMixin = (T) =>
    class extends FileModelMixin(T) {
        /** @type {boolean} */
        has_thumbnail;
        /** @type {string} */
        thumbnail_access_token;

        get thumbnailUrl() {
            // We don't force the size for video thumbnail to not alter the aspect
            // ratio
            const size = this.isPdf ? { width: 180, height: 110 } : {};
            // empty params are ignored by `imageUrl`
            return imageUrl("ir.attachment", this.id, "thumbnail", {
                access_token: this.thumbnail_access_token,
                crop: "top",
                unique: this.checksum,
                ...size,
            });
        }

        get textThumbnailUrl() {
            if (this.id < 0) {
                return "";
            }
            return url(`/mail/attachment/render_text/${encodeURIComponent(this.id)}`, {
                ...this.urlQueryParams,
                head: "1",
            });
        }

        get defaultSource() {
            if (this.isText) {
                return url(
                    `/mail/attachment/render_text/${encodeURIComponent(this.id)}`,
                    this.urlQueryParams
                );
            }
            return super.defaultSource;
        }
    };
