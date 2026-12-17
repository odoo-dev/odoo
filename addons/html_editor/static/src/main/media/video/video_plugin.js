import { Plugin } from "@html_editor/plugin";
import { VideoSelector } from "@html_editor/main/media/media_dialog/video_selector";
import {
    getVideoElementData,
    matchKnownVideoUrl,
    matchPlatformUrl,
    renderVideoElements,
    VIDEO_CLASS,
} from "./video_providers";
import { chooseVideoOptions } from "./video_options_dialog/video_options_dialog";
import { _t } from "@web/core/l10n/translation";

/** The attributes of a video element describing its video and its options. */
const VIDEO_DATA_ATTRIBUTES = [
    "data-platform",
    "data-base-url",
    "data-embed-url",
    "data-video-id",
    "data-video-options",
    "data-is-vertical",
    // set by the old versions of the editor
    "data-oe-expression",
    "data-src",
];

export class VideoPlugin extends Plugin {
    static id = "video";
    static dependencies = ["history", "dom", "dialog"];
    static shared = ["editVideoElement"];
    static defaultConfig = {
        allowVideo: true,
        allowVideoFile: false,
    };

    /** @type {import("plugins").EditorResources} */
    resources = {
        ...(this.config.allowVideo && {
            media_dialog_extra_tabs: {
                id: "VIDEOS",
                title: _t("Videos"),
                Component: this.componentForMediaDialog,
                sequence: 30,
                props: {
                    allowVideoFile: !!this.config.allowVideoFile,
                },
            },
            paste_media_url_command_providers: this.getCommandForVideoUrlPaste.bind(this),
            media_manager_video_element_providers: this.createVideoElementFromUrl.bind(this),
        }),
    };

    get componentForMediaDialog() {
        return VideoSelector;
    }

    /**
     * Provide a powerbox command to embed the video in the document if the url is supported.
     * The command is based on the subclasses implementation of :
     *  - isValidVideoUrl static method
     *  - embedCommandTitle static property
     *  - embedCommandDescription static property
     *
     * @param {string} url
     * @returns {Object|undefined}
     */
    getCommandForVideoUrlPaste(url) {
        const match = matchPlatformUrl(url);
        if (match) {
            const { provider, urlMatch } = match;
            return {
                title: _t("Embed %s Video", provider.name),
                description: _t("Embed the %s video in the document.", provider.name),
                icon: "play_circle",
                run: () => this.insertVideoElement(urlMatch, provider),
            };
        }
    }

    /**
     * Insert a video element in the document based on the provided url.
     *
     * @param {array} urlMatch The result of the regex match of the url
     * @param {type} platform The video platform Class
     */
    insertVideoElement(urlMatch, platform) {
        const videoData = platform.getVideoUrlData(urlMatch);
        const videoElement = this.createVideoElement(videoData);
        this.dependencies.dom.insert(videoElement);
        this.dependencies.history.commit();
    }

    /**
     * Build the element of a video from its url.
     *
     * @param {Object} params
     * @param {string} params.url
     * @param {boolean} [params.isVideoFile] whether the url is a video file
     * @param {Object} [params.options] the options of the video, overriding
     *      those of its url
     * @returns {HTMLElement|undefined} undefined if the url is not the video
     *      of a supported platform, or a video file when they are not allowed
     */
    createVideoElementFromUrl({ url, isVideoFile = false, options }) {
        if (isVideoFile && !this.config.allowVideoFile) {
            return;
        }
        const match = matchKnownVideoUrl(url, { isVideoFile });
        if (!match) {
            return;
        }
        const { provider, urlMatch } = match;
        return this.createVideoElement({
            ...provider.getVideoUrlData(urlMatch, options),
            baseUrl: url,
        });
    }

    /**
     * Edit the options of a video of the document (built by
     * `renderVideoElements`, the embedded videos have their own menu). The rest
     * of the video is kept: its size, alignment, description...
     *
     * @param {HTMLElement} videoEl
     */
    async editVideoElement(videoEl) {
        const videoElementData = getVideoElementData(videoEl);
        if (!videoElementData) {
            return;
        }
        const videoData = await this.openVideoOptionsDialog({
            ...videoElementData,
            confirmLabel: _t("Save"),
        });
        if (videoData) {
            const oldMediaEl = videoEl.closest(`.${VIDEO_CLASS}`);
            const newMediaEl = this.createVideoElement(videoData);
            if (newMediaEl.classList.contains(VIDEO_CLASS)) {
                for (const { name, value } of oldMediaEl.attributes) {
                    if (!VIDEO_DATA_ATTRIBUTES.includes(name)) {
                        newMediaEl.setAttribute(name, value);
                    }
                }
            }
            oldMediaEl.replaceWith(newMediaEl);
            this.trigger("on_media_replaced_handlers", { newMediaEl });
            this.dependencies.history.commit();
        }
    }

    /**
     * @param {Object} params see `chooseVideoOptions`
     * @returns {Promise<Object|undefined>} see `chooseVideoOptions`
     */
    openVideoOptionsDialog(params) {
        return chooseVideoOptions(this.dependencies.dialog.addDialog, params);
    }

    /**
     * @param {Object} videoData see `getVideoUrlData` of the providers
     * @returns {HTMLElement} the element to insert in the document
     */
    createVideoElement(videoData) {
        return renderVideoElements([videoData], {
            document: this.document,
            iframeTitle: _t("Video player"),
        })[0];
    }
}
