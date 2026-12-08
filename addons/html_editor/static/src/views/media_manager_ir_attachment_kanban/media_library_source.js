import { rpc } from "@web/core/network/rpc";
import { DEFAULT_PALETTE } from "@html_editor/utils/color";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { externalMediaSources } from "./external_media";

/** The media library sends more results than that, as the media dialog did. */
const PAGE_SIZE = 10;

/**
 * The colors of an illustration of the media library which are those of the
 * default palette: they become the colors of the theme (dynamic SVG).
 *
 * @param {string} url
 * @returns {Promise<Object|null>} the colors by key ("c1" to "c5"), null if none
 */
async function getDynamicColors(url) {
    let svg;
    try {
        const response = await fetch(url);
        if (!response.headers.get("content-type")?.startsWith("image/svg+xml")) {
            return null;
        }
        svg = await response.text();
    } catch {
        // e.g. CORS misconfigured on the media library: a static image
        return null;
    }
    const htmlStyle = getHtmlStyle(document);
    const dynamicColors = {};
    for (const [colorId, color] of Object.entries(DEFAULT_PALETTE)) {
        if (svg.toUpperCase().includes(color.toUpperCase())) {
            dynamicColors[`c${colorId}`] = getCSSVariableValue(`o-color-${colorId}`, htmlStyle);
        }
    }
    return Object.keys(dynamicColors).length ? dynamicColors : null;
}

/** @type {import("./external_media").ExternalMediaSource} */
const mediaLibrarySource = {
    async search(query, offset) {
        let response;
        try {
            response = await rpc(
                "/html_editor/media_library_search",
                { query, offset },
                {
                    silent: true,
                }
            );
        } catch {
            // the media library cannot be reached: no result
            return { media: [], hasMore: false };
        }
        const media = (response.media || []).slice(0, PAGE_SIZE).map((record) => ({
            id: String(record.id),
            source: "media_library",
            thumbnailUrl: record.thumbnail_url,
            name: record.tooltip || "",
            author: record.author,
            authorUrl: record.author_link,
        }));
        return { media, hasMore: offset + media.length < (response.results || 0) };
    },

    async save(media, { query }) {
        const entries = await Promise.all(
            media.map(async ({ id, thumbnailUrl }) => {
                const dynamicColors = await getDynamicColors(thumbnailUrl);
                return [
                    id,
                    {
                        query,
                        is_dynamic_svg: !!dynamicColors,
                        dynamic_colors: dynamicColors || undefined,
                    },
                ];
            })
        );
        const attachments = await rpc("/html_editor/save_library_media", {
            media: Object.fromEntries(entries),
        });
        // the route does not keep the order of the media
        return media.map(({ id }) =>
            attachments.find((attachment) => attachment.library_media_id === id)
        );
    },
};

externalMediaSources.add("media_library", mediaLibrarySource, { sequence: 20 });
