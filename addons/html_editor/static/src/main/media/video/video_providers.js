import { Youtube } from "@html_editor/main/media/video/providers/youtube";
import { Dailymotion } from "@html_editor/main/media/video/providers/dailymotion";
import { Vimeo } from "@html_editor/main/media/video/providers/vimeo";
import { GDriveVideo } from "@html_editor/main/media/video/providers/gdrive_video";
import { Instagram } from "@html_editor/main/media/video/providers/instagram";
import { Facebook } from "@html_editor/main/media/video/providers/facebook";
import { Twitch } from "@html_editor/main/media/video/providers/twitch";
import { Loom } from "@html_editor/main/media/video/providers/loom";
import { VideoFile } from "@html_editor/main/media/video/providers/video_file";

/**
 * The video pipe of the editor: find the provider of a video url and build the
 * element inserted in the document. The url validation and the embed url
 * building stay in the providers (see `providers/`).
 */

/** The third party video platforms. */
export const PLATFORMS = {
    youtube: Youtube,
    instagram: Instagram,
    facebook: Facebook,
    gDrive: GDriveVideo,
    dailymotion: Dailymotion,
    vimeo: Vimeo,
    twitch: Twitch,
    loom: Loom,
};

/** The platforms, plus the video files referenced by their url. */
export const VIDEO_PROVIDERS = {
    ...PLATFORMS,
    [VideoFile.id]: VideoFile,
};

/**
 * The mimetype of the url attachments of a platform's videos (see
 * SUPPORTED_VIDEO_URL_MIMETYPES on the server).
 *
 * @param {typeof PLATFORMS[string]} platform
 * @returns {string}
 */
export function getVideoMimetype(platform) {
    return `video/x-${platform.id.toLowerCase()}`;
}

/** The mimetypes of the url attachments of the platforms' videos. */
export const VIDEO_URL_MIMETYPES = Object.values(PLATFORMS).map(getVideoMimetype);

/**
 * The mimetypes of the url attachments of the video files: those the browsers
 * can play (see `VideoFile`).
 */
export const VIDEO_FILE_MIMETYPES = VideoFile.playableMimetypes;

/**
 * The url and the options of a video element built by
 * {@link renderVideoElements} (or by an older version of the editor), to edit
 * it. The options of a platform's video are encoded in its embed url, those of
 * a video file are the attributes of its `<video>` element.
 *
 * @param {HTMLElement} el the video element, or an element inside it
 * @returns {{ url: string, options: Object, isVideoFile: boolean } | null}
 *      null if it is not a video of a supported platform nor a video file
 */
export function getVideoElementData(el) {
    const videoEl = el.closest(`.${VIDEO_CLASS}`);
    if (!videoEl) {
        return null;
    }
    const isVertical = videoEl.dataset.isVertical === "true";
    const playerEl = videoEl.querySelector("video");
    if (videoEl.dataset.platform === VideoFile.id || playerEl) {
        const url = videoEl.dataset.baseUrl || playerEl?.getAttribute("src");
        if (!url) {
            return null;
        }
        const { options } = VideoFile.getVideoUrlData([url], {
            ...JSON.parse(videoEl.dataset.videoOptions || "{}"),
            ...(playerEl && VideoFile.getOptionsFromElement(playerEl)),
        });
        return { url, options: { ...options, isVertical }, isVideoFile: true };
    }
    let embedUrl =
        videoEl.dataset.embedUrl ||
        videoEl.querySelector("iframe")?.getAttribute("src") ||
        // the iframes of the old versions of the editor
        videoEl.dataset.oeExpression ||
        videoEl.dataset.src;
    if (embedUrl?.startsWith("//")) {
        embedUrl = "https:" + embedUrl;
    }
    const match = embedUrl && matchPlatformUrl(embedUrl);
    if (!match) {
        return null;
    }
    const { options } = match.provider.getVideoUrlData(match.urlMatch);
    return {
        url: videoEl.dataset.baseUrl || embedUrl,
        options: { ...options, isVertical },
        isVideoFile: false,
    };
}

/** url -> Promise<string>: Vimeo asks its api for each thumbnail */
const thumbnailUrls = new Map();

/**
 * The thumbnail of a platform's video, "" if the platform has none (Google
 * Drive, Facebook, ...) or if it could not be fetched.
 *
 * @param {string} url the url of the video
 * @returns {Promise<string>}
 */
export function getVideoThumbnailUrl(url) {
    if (!thumbnailUrls.has(url)) {
        thumbnailUrls.set(url, fetchVideoThumbnailUrl(url));
    }
    return thumbnailUrls.get(url);
}

async function fetchVideoThumbnailUrl(url) {
    const match = matchPlatformUrl(url);
    if (!match?.provider.getThumbnailUrl) {
        return "";
    }
    const { provider, urlMatch } = match;
    try {
        // the thumbnail url is a promise for some platforms (Vimeo)
        return (await provider.getVideoUrlData(urlMatch).thumbnailUrlGetter()) || "";
    } catch {
        return ""; // e.g. the Vimeo api is not reachable
    }
}

/** The class of the video elements built by {@link renderVideoElements}. */
export const VIDEO_CLASS = "media_iframe_video";

/** The videos of the document: built by {@link renderVideoElements} or embedded. */
export const VIDEO_ELEMENT_SELECTOR = `.${VIDEO_CLASS}, [data-embedded='video']`;

/**
 * Find the platform of a video url.
 *
 * @param {string} url
 * @returns {{ provider: typeof PLATFORMS[string], urlMatch: Array } | null}
 */
export function matchPlatformUrl(url) {
    for (const provider of Object.values(PLATFORMS)) {
        const urlMatch = provider.isValidVideoUrl(url);
        if (urlMatch) {
            return { provider, urlMatch };
        }
    }
    return null;
}

/**
 * The provider of the url of a known video, without checking a video file
 * again (e.g. a video of the media library, or of the document).
 *
 * @param {string} url
 * @param {Object} [params]
 * @param {boolean} [params.isVideoFile=false]
 * @returns {{ provider: typeof VIDEO_PROVIDERS[string], urlMatch: Array } | null}
 */
export function matchKnownVideoUrl(url, { isVideoFile = false } = {}) {
    return isVideoFile ? { provider: VideoFile, urlMatch: [url] } : matchPlatformUrl(url);
}

/**
 * Find the provider of a video url: a platform, or a video file when they are
 * allowed (checking a video file loads it, hence the promise).
 *
 * @param {string} url
 * @param {Object} [params]
 * @param {boolean} [params.allowVideoFile=false]
 * @returns {Promise<{ provider: typeof VIDEO_PROVIDERS[string], urlMatch: Array } | null>}
 */
export async function matchVideoUrl(url, { allowVideoFile = false } = {}) {
    if (!URL.canParse(url)) {
        return null;
    }
    const platformMatch = matchPlatformUrl(url);
    if (platformMatch || !allowVideoFile) {
        return platformMatch;
    }
    const urlMatch = await VideoFile.isValidVideoUrl(url);
    return urlMatch ? { provider: VideoFile, urlMatch } : null;
}

/**
 * Build the elements to insert in the document for the given videos.
 *
 * @param {Array<Object>} videos the video data (see `getVideoUrlData` of the
 *      providers): { baseUrl, platform, videoId, embedUrl, options }
 * @param {Object} [params]
 * @param {Document} [params.document]
 * @param {string} [params.iframeTitle] given by the caller: the translations
 *      are not available in the minimal frontend bundle, which has this file
 * @returns {HTMLElement[]}
 */
export function renderVideoElements(videos, { document = window.document, iframeTitle } = {}) {
    return videos.map((videoData) => {
        const div = document.createElement("div");
        div.classList.add(VIDEO_CLASS);
        div.dataset.platform = videoData.platform;
        div.dataset.baseUrl = videoData.baseUrl;
        div.dataset.embedUrl = videoData.embedUrl;
        if (videoData.platform === VideoFile.id) {
            // A video file has no id, and its options are not encoded in its
            // url: the container has to carry them, being the only thing the
            // `<video>` element can be rebuilt from.
            div.dataset.videoOptions = JSON.stringify(videoData.options || {});
        } else {
            div.dataset.videoId = videoData.videoId;
        }
        let sizeClass = "media_iframe_video_size";
        if (videoData.options?.isVertical) {
            div.dataset.isVertical = "true";
            sizeClass = "media_iframe_video_size_for_vertical";
        }
        div.innerHTML = `
            <div class="css_editable_mode_display"></div>
            <div class="${sizeClass}" contenteditable="false"></div>
        `;
        const playerEl = VIDEO_PROVIDERS[videoData.platform].createPlayerElement(
            videoData,
            document
        );
        if (iframeTitle && playerEl.tagName === "IFRAME") {
            playerEl.title = iframeTitle;
        }
        div.append(playerEl);
        return div;
    });
}
