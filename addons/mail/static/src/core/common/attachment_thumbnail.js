import { assignDefined } from "@mail/utils/common/misc";

import { FileModel } from "@web/core/file_viewer/file_model";
import { rpc } from "@web/core/network/rpc";
import { generatePdfThumbnail } from "@web/core/utils/pdfjs";
import { url } from "@web/core/utils/urls";

/**
 * Thumbnails of PDF and videos are rendered by the browser (the server cannot
 * render them), then saved on the attachment, which requires the write access
 * to the attachment, or its `ownership_token` for the user who uploaded it.
 */

/**
 * @param {string} src
 * @returns {Promise<string|null|undefined>} the base64 JPEG of the middle frame,
 *  `null` if the video has no video track, `undefined` if it cannot be decoded
 */
function generateVideoThumbnail(src) {
    return new Promise((resolve) => {
        const video = document.createElement("video");
        video.preload = "metadata";
        video.src = src;
        video.addEventListener("error", () => resolve(), { once: true });
        video.addEventListener(
            "loadedmetadata",
            () => {
                if (video.videoWidth === 0 || video.videoHeight === 0) {
                    // No video track or browser can't decode the video: avoid drawing empty canvas
                    resolve(null);
                    return;
                }
                const thumbnailCanvas = document.createElement("canvas");
                const ratio = Math.min(320 / video.videoWidth, 196 / video.videoHeight);
                const width = video.videoWidth * ratio;
                const height = video.videoHeight * ratio;
                thumbnailCanvas.width = width;
                thumbnailCanvas.height = height;
                video.currentTime = (Number.isFinite(video.duration) ? video.duration : 0) / 2;
                video.addEventListener(
                    "seeked",
                    () => {
                        thumbnailCanvas
                            .getContext("2d")
                            .drawImage(
                                video,
                                0,
                                0,
                                video.videoWidth,
                                video.videoHeight,
                                0,
                                0,
                                width,
                                height
                            );
                        const thumbnail = thumbnailCanvas
                            .toDataURL("image/jpeg")
                            .replace("data:image/jpeg;base64,", "");
                        resolve(thumbnail);
                    },
                    { once: true }
                );
            },
            { once: true }
        );
    });
}

/**
 * Render and save the thumbnail of a PDF or video attachment.
 *
 * @param {Object} attachment
 * @param {number} attachment.id
 * @param {string} attachment.mimetype
 * @param {Object} [tokens] only needed when the user has no write access to the
 *  attachment: without them, the thumbnail is saved with the user's access rights
 * @param {string} [tokens.ownershipToken] to read the PDF and save the thumbnail
 * @param {string} [tokens.rawAccessToken] to read the video
 */
export async function generateAttachmentThumbnail(
    { id, mimetype },
    { ownershipToken, rawAccessToken } = {}
) {
    const file = Object.assign(new FileModel(), { id, mimetype, raw_access_token: rawAccessToken });
    let thumbnail;
    if (file.isPdf) {
        ({ thumbnail } = await generatePdfThumbnail(
            url(
                `/mail/attachment/pdf_first_page/${id}`,
                assignDefined({}, { access_token: ownershipToken })
            )
        ));
    }
    if (file.isVideo) {
        thumbnail = await generateVideoThumbnail(file.defaultSource);
    }
    // null: no video track or the browser couldn't decode the video, let the server set the fallback thumbnail
    if (thumbnail !== undefined) {
        await rpc(
            "/mail/attachment/update_thumbnail",
            assignDefined(
                { attachment_id: id, thumbnail: thumbnail ?? "" },
                { access_token: ownershipToken }
            )
        );
    }
}

let queue = Promise.resolve();
/** ids of the attachments queued or already processed during this page session */
const queuedIds = new Set();

/**
 * Render and save the missing thumbnails of the given attachments, e.g. when
 * an internal user displays them in the backend, so that they are previewed
 * anywhere else, like on portal pages. One attachment after the other, calls
 * included, as `generatePdfThumbnail` changes the global state of pdf.js.
 *
 * Each attachment is queued once per page session, whichever the caller (a
 * reload before the end of the queue does not queue it again). Best effort: an
 * attachment that cannot be rendered is skipped, and is not retried before the
 * page is reloaded.
 *
 * No token is given: the user needs the write access to the attachments, else
 * their thumbnails cannot be saved and they are skipped.
 *
 * @param {{ id: number, mimetype: string, has_thumbnail: boolean }[]} attachments
 *  already read: no RPC is made when they all have a thumbnail
 */
export function generateMissingAttachmentThumbnails(attachments) {
    const missing = attachments.filter(
        ({ id, has_thumbnail }) => !has_thumbnail && !queuedIds.has(id)
    );
    if (!missing.length) {
        return queue;
    }
    missing.forEach(({ id }) => queuedIds.add(id));
    queue = queue.then(async () => {
        for (const attachment of missing) {
            try {
                await generateAttachmentThumbnail(attachment);
            } catch {
                // try the next attachment
            }
        }
    });
    return queue;
}

/**
 * Same as `generateMissingAttachmentThumbnails`, reading the attachments first.
 *
 * @param {number[]} attachmentIds
 */
export async function generateMissingAttachmentThumbnailsFromIds(attachmentIds) {
    if (!attachmentIds.length) {
        return;
    }
    let attachments;
    try {
        attachments = await rpc("/web/dataset/call_kw/ir.attachment/read", {
            model: "ir.attachment",
            method: "read",
            args: [attachmentIds, ["mimetype", "has_thumbnail"]],
            kwargs: {},
        });
    } catch {
        return; // best effort
    }
    await generateMissingAttachmentThumbnails(attachments);
}
