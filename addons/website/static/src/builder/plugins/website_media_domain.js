import {
    getRecordAttachmentsDomain,
    IMAGES_DOMAIN,
    MEDIA_MANAGER_BASE_DOMAIN,
    PUBLIC_DOMAIN,
} from "@html_editor/main/media/media_manager/domain_helper";
import { Domain } from "@web/core/domain";

/**
 * Website designing: the public media library, without the images generated
 * by the website itself (logo, favicon, ...) nor the theme images (identified
 * by their `key`).
 */
export const WEBSITE_DOMAIN = Domain.and([
    MEDIA_MANAGER_BASE_DOMAIN,
    PUBLIC_DOMAIN,
    [["key", "=", false], "|", ["url", "=", false], "!", ["url", "=like", "/web/image/website.%"]],
]).toList();

/**
 * Website designing of a record (page, blog post, course, ...): the website
 * media library, the media attached to the edited record, as the media
 * uploaded for a record other than a view are not public, and the images of
 * the edited website: the copy of its logo, the one bound to its `logo` field
 * being hidden (see `_ensure_logo_media_attachment`).
 *
 * @param {string} resModel
 * @param {number} [resId]
 * @param {number} [websiteId] the edited website
 */
export function getWebsiteRecordDomain(resModel, resId, websiteId) {
    const domains = [
        WEBSITE_DOMAIN,
        Domain.and([MEDIA_MANAGER_BASE_DOMAIN, getRecordAttachmentsDomain(resModel, resId)]),
    ];
    if (websiteId) {
        domains.push(
            Domain.and([
                MEDIA_MANAGER_BASE_DOMAIN,
                IMAGES_DOMAIN,
                [
                    ["res_model", "=", "website"],
                    ["res_id", "=", websiteId],
                    ["res_field", "=", false],
                ],
            ])
        );
    }
    return Domain.or(domains).toList();
}
