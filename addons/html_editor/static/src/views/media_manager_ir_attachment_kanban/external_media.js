import { registry } from "@web/core/registry";

/**
 * @typedef {Object} ExternalMedia a media found outside the database
 * @property {string} id unique within its source
 * @property {string} source the key of its source in `externalMediaSources`
 * @property {string} thumbnailUrl
 * @property {string} name the alternative text of its thumbnail
 * @property {string} [author]
 * @property {string} [authorUrl]
 *
 * @typedef {Object} ExternalMediaSearchResult
 * @property {ExternalMedia[]} media
 * @property {boolean} hasMore whether the next results can be loaded
 * @property {{ title: string, subtitle?: string, Component?: Function, props?: Object }} [error]
 *      displayed instead of the results of the source, e.g. to set it up
 *
 * @typedef {Object} ExternalMediaSource (their results are mixed in the order
 *      of the `sequence` they are added with)
 * @property {(query: string, offset: number, context: { env: Object, reload: Function }) => Promise<ExternalMediaSearchResult>} search
 *      `reload` searches the sources again (e.g. once this one is set up)
 * @property {(media: ExternalMedia[], params: { query: string, resModel: string, resId: number, env: Object }) => Promise<Object[]>} save
 *      create the attachments of the chosen media; returns their data (see
 *      `_get_media_info`), in the same order (no data for a media that could
 *      not be saved)
 */

/**
 * The sources of media from outside the database (e.g. the media library,
 * Unsplash). With its `useMediaLibrary` option, the media manager lists their
 * results after the attachments matching a searched text.
 */
export const externalMediaSources = registry.category("html_editor.media_manager_external_sources");

/** @returns {[string, ExternalMediaSource][]} */
export function getExternalMediaSources() {
    return externalMediaSources.getEntries();
}

/**
 * Mix the results of the sources: one result of each source in turn, as the
 * media dialog did.
 *
 * @param {ExternalMedia[][]} results the results of each source
 * @returns {ExternalMedia[]}
 */
export function interleave(results) {
    const mixed = [];
    const length = Math.max(0, ...results.map((media) => media.length));
    for (let index = 0; index < length; index++) {
        for (const media of results) {
            if (index < media.length) {
                mixed.push(media[index]);
            }
        }
    }
    return mixed;
}

/**
 * Create the attachments of the chosen media, each by its source.
 *
 * @param {ExternalMedia[]} media
 * @param {{ query: string, resModel: string, resId: number, env: Object }} params
 * @returns {Promise<Object[]>} the data of the attachments, in the order of `media`
 */
export async function saveExternalMedia(media, params) {
    const attachments = new Map();
    const sources = Object.fromEntries(getExternalMediaSources());
    await Promise.all(
        Object.entries(Object.groupBy(media, (item) => item.source)).map(
            async ([sourceName, sourceMedia]) => {
                const saved = await sources[sourceName].save(sourceMedia, params);
                sourceMedia.forEach((item, index) => attachments.set(item, saved[index]));
            }
        )
    );
    return media.map((item) => attachments.get(item)).filter(Boolean);
}
