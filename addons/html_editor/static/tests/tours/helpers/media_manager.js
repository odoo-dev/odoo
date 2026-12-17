/**
 * Steps of the tours using the media manager: the dialog listing the media
 * (attachments) to insert in an editor, or to replace a media with.
 */

/** The media manager, when it is not behind another dialog. */
export const MEDIA_MANAGER = ".modal:not(.o_inactive_modal):has(.media-manager-kanban-view)";

/**
 * @param {string} name the name of the image (the alt of its thumbnail)
 * @returns {string} the selector of the card of the image
 */
export function imageCard(name) {
    return `${MEDIA_MANAGER} .o_kanban_record:has(img[alt='${name}'])`;
}

/**
 * @param {string} name the name of the video, e.g. "YouTube - <video id>"
 * @returns {string} the selector of the card of the video
 */
export function videoCard(name) {
    return `${MEDIA_MANAGER} .o_kanban_record:has(.o_video_thumbnail):has([title='${name}'])`;
}

/**
 * @param {string} name the name of the document
 * @returns {string} the selector of the card of the document
 */
export function documentCard(name) {
    return `${MEDIA_MANAGER} .o_kanban_record:has(.o_image_thumbnail[title='${name}'])`;
}

export function waitForMediaManager() {
    return {
        content: "Wait for the media manager",
        trigger: `${MEDIA_MANAGER} .o_kanban_renderer`,
    };
}

/**
 * Click the card of an image: it replaces the media right away, or it is
 * selected when several media can be inserted (see `confirmMediaManager`).
 *
 * @param {string} name
 */
export function selectImage(name) {
    return {
        content: `Select the image "${name}"`,
        trigger: `${imageCard(name)} .o_kanban_image`,
        run: "click",
    };
}

/**
 * Click the card of a video. Its options are then set in the video options
 * dialog (see `confirmVideoOptions`), unless they are given by the editor
 * (e.g. a background video).
 *
 * @param {string} name
 */
export function selectVideo(name) {
    return {
        content: `Select the video "${name}"`,
        trigger: `${videoCard(name)} .o_kanban_image`,
        run: "click",
    };
}

/**
 * Click the card of a document: see `selectImage`.
 *
 * @param {string} name
 */
export function selectDocument(name) {
    return {
        content: `Select the document "${name}"`,
        trigger: `${documentCard(name)} .o_kanban_image`,
        run: "click",
    };
}

/**
 * Import an image from its url. It is chosen right away when a single media is
 * expected (e.g. to replace an image), otherwise its card is listed, named
 * after the last segment of the url.
 *
 * @param {string} url
 */
export function importImageLink(url) {
    return importLink(url, ".btn-import-url");
}

/**
 * Import the video of a platform from its url. It is chosen right away when a
 * single media is expected, otherwise its card is listed, named
 * "<platform> - <video id>".
 *
 * @param {string} url
 */
export function importVideoLink(url) {
    return importLink(url, ".btn-import-video-url");
}

function importLink(url, buttonSelector) {
    return [
        {
            content: "Display the url input",
            trigger: `${MEDIA_MANAGER} ${buttonSelector}`,
            run: "click",
        },
        {
            content: "Enter the url",
            trigger: `${MEDIA_MANAGER} input.o_we_url_input`,
            run: `edit ${url}`,
        },
        {
            content: "Wait for the url to be validated",
            trigger: `${MEDIA_MANAGER} .o_we_url_success`,
        },
        {
            content: "Import the url",
            trigger: `${MEDIA_MANAGER} ${buttonSelector}`,
            run: "click",
        },
    ];
}

/** Insert the selected media, when several media can be inserted. */
export function confirmMediaManager() {
    return {
        content: "Insert the selected media",
        trigger: `${MEDIA_MANAGER} .o_select_button:enabled`,
        run: "click",
    };
}

export function closeMediaManager() {
    return {
        content: "Close the media manager",
        trigger: `${MEDIA_MANAGER} .o_form_button_cancel`,
        run: "click",
    };
}

/** Insert the chosen video with the options set in the video options dialog. */
export function confirmVideoOptions() {
    return {
        content: "Insert the video",
        trigger: ".o_video_options_dialog .modal-footer .btn-primary",
        run: "click",
    };
}
