import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { externalMediaSources } from "@html_editor/views/media_manager_ir_attachment_kanban/external_media";
import { UnsplashError } from "../unsplash_error/unsplash_error";

const PAGE_SIZE = 30;
/** The height of the thumbnails, as the media dialog asked them. */
const THUMBNAIL_HEIGHT = 256;

/**
 * @param {string|number} error the error of the unsplash service
 * @param {Function} reload search again
 * @returns {Object} the error displayed by the media manager
 */
function getError(error, reload) {
    const messages = {
        key_not_found: {
            title: _t("Setup Unsplash to access royalty free photos."),
            subtitle: "",
        },
        401: {
            title: _t("Unauthorized Key"),
            subtitle: _t("Please check your Unsplash access key and application ID."),
        },
        403: {
            title: _t("Search is temporarily unavailable"),
            subtitle: _t(
                "The max number of searches is exceeded. Please retry in an hour or extend to a better account."
            ),
        },
    };
    const { title, subtitle } = messages[error] || {
        title: _t("Something went wrong"),
        subtitle: _t("Please check your internet connection or contact administrator."),
    };
    return {
        title,
        subtitle,
        Component: UnsplashError,
        props: {
            title,
            subtitle,
            showCredentials: ["key_not_found", 401].includes(error),
            hasCredentialsError: error === 401,
            submitCredentials: async (key, appId) => {
                await rpc("/web_unsplash/save_unsplash", { key, appId });
                await reload();
            },
        },
    };
}

/** @type {import("@html_editor/views/media_manager_ir_attachment_kanban/external_media").ExternalMediaSource} */
const unsplashSource = {
    async search(query, offset, { env, reload }) {
        let result;
        try {
            result = await env.services.unsplash.getImages(query, offset, PAGE_SIZE);
        } catch (error) {
            if (error === "no_access") {
                // the user cannot use Unsplash: no result
                return { media: [], hasMore: false };
            }
            return { media: [], hasMore: false, error: getError(error, reload) };
        }
        const media = result.images.map((record) => {
            const thumbnailUrl = new URL(record.urls.regular);
            thumbnailUrl.searchParams.set("h", THUMBNAIL_HEIGHT);
            thumbnailUrl.searchParams.delete("w");
            return {
                id: record.id,
                source: "unsplash",
                thumbnailUrl: thumbnailUrl.href,
                name: record.alt_description || record.user.name,
                author: record.user.name,
                authorUrl: record.user.links.html,
                record,
            };
        });
        return { media, hasMore: !result.isMaxed };
    },

    async save(media, { query, resModel, resId, env }) {
        let attachments = [];
        await env.services.unsplash.uploadUnsplashRecords(
            media.map((item) => ({ ...item.record, query })),
            { resModel, resId },
            (uploaded) => {
                attachments = uploaded;
            }
        );
        // the url of an attachment is /unsplash/<id of the photo>/<query>
        return media.map((item) =>
            attachments.find((attachment) => attachment.url?.split("/")[2] === item.id)
        );
    },
};

externalMediaSources.add("unsplash", unsplashSource, { sequence: 10 });
