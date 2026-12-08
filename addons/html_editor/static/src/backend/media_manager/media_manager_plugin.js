import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { Domain } from "@web/core/domain";
import {
    getRecordDomain,
    IMAGES_DOMAIN,
    VIDEO_FILES_DOMAIN,
    VIDEOS_DOMAIN,
} from "@html_editor/main/media/media_manager/domain_helper";
import {
    VIDEO_CLASS,
    VIDEO_ELEMENT_SELECTOR,
    VIDEO_FILE_MIMETYPES,
    VIDEO_URL_MIMETYPES,
} from "@html_editor/main/media/video/video_providers";
import { applyMediaClasses } from "@html_editor/main/media/media_dialog/media_dialog_utils";
import { DocumentSelector } from "@html_editor/main/media/media_dialog/document_selector";
import { IconSelector } from "@html_editor/main/media/media_dialog/icon_selector";
import { ImageSelector } from "@html_editor/main/media/media_dialog/image_selector";
import { VideoSelector } from "@html_editor/main/media/media_dialog/video_selector";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { chooseVideoOptions } from "@html_editor/main/media/video/video_options_dialog/video_options_dialog";
import { loadImage } from "@html_editor/utils/image_processing";
import { closestElement } from "@html_editor/utils/dom_traversal";
import { getCSSVariableValue, getHtmlStyle } from "@html_editor/utils/formatting";
import { IMAGE_TYPE, VIDEO_TYPE } from "@html_editor/main/media/media_manager/helpers";
import {
    getBaseResId,
    getMediaManagerDialogProps,
    MediaManagerDialog,
} from "./media_manager_dialog";

/**
 * The media of each kind, see `allowedMediaTypes` of `openMediaManager`.
 * FILE_TYPE has none yet: it is never available.
 */
const MEDIA_TYPE_DOMAINS = {
    [IMAGE_TYPE]: IMAGES_DOMAIN,
    [VIDEO_TYPE]: VIDEOS_DOMAIN,
};

/**
 * @typedef {((recordInfo: Object) => Array|undefined)[]} media_manager_domain_providers
 * The domain of the media listed in the media manager, given the edited
 * record ({ resModel, resId, ... }), to adapt them to the context the editor
 * is used in (see domain_helper.js). The first domain provided is used, the
 * media of the edited record by default.
 */

/**
 * @typedef {((params: { url: string, isVideoFile?: boolean, options?: Object }) => HTMLElement|undefined)[]} media_manager_video_element_providers
 * Build the element of a video chosen in the media manager, with its options
 * (see VideoPlugin). The videos are only listed when there is a provider.
 */

/**
 * Opens the media manager instead of the media dialog. The media manager relies
 * on backend views (SelectCreateDialog, kanban view), so this plugin is only
 * part of the backend assets: the editors of the frontend keep the MediaPlugin.
 */
export class MediaManagerPlugin extends MediaPlugin {
    /**
     * @param {Object} recordInfo the edited record ({ resModel, resId, ... })
     * @returns {Array} the domain of the media to list, see
     *      `media_manager_domain_providers`
     */
    getDomain(recordInfo) {
        for (const provider of this.getResource("media_manager_domain_providers")) {
            const domain = provider(recordInfo);
            if (domain) {
                return domain;
            }
        }
        return getRecordDomain(recordInfo.resModel, getBaseResId(recordInfo.resId));
    }

    /**
     * The media of a kind: the videos are those of the platforms, and the
     * video files when the editor allows them (`allowVideoFile`).
     *
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} type
     * @returns {Array}
     */
    getMediaTypeDomain(type) {
        if (type === VIDEO_TYPE && this.config.allowVideoFile) {
            return Domain.or([VIDEOS_DOMAIN, VIDEO_FILES_DOMAIN]).toList();
        }
        return MEDIA_TYPE_DOMAINS[type];
    }

    /**
     * The kinds of media the media manager can list and import here: the
     * images, and the videos when the editor can insert them.
     *
     * @returns {import("@html_editor/main/media/media_manager/helpers").MediaType[]}
     */
    getAvailableMediaTypes() {
        const mediaTypes = [IMAGE_TYPE];
        if (this.getResource("media_manager_video_element_providers").length) {
            mediaTypes.push(VIDEO_TYPE);
        }
        return mediaTypes;
    }

    /**
     * Whether the media manager lists the media of the external sources
     * (media library, Unsplash...) for a searched text: in the html fields and
     * the views, as the media dialog did, unless the editor config or the
     * caller decide.
     *
     * @param {Object} recordInfo the edited record ({ resModel, field, type, ... })
     * @param {Object} params see `openMediaManager`
     * @returns {boolean}
     */
    useMediaLibrary(recordInfo, params) {
        const { resModel, field, type } = recordInfo;
        return !!(
            params.useMediaLibrary ??
            this.config.mediaModalParams?.useMediaLibrary ??
            (field && ((resModel === "ir.ui.view" && field === "arch") || type === "html"))
        );
    }

    /**
     * The illustrations of the media library are dynamic SVGs: their url
     * gives their colors, set to those of the edited document.
     *
     * @param {string} url
     * @returns {string}
     */
    getThemeColoredUrl(url) {
        if (!url?.startsWith("/html_editor/shape/") && !url?.startsWith("/web_editor/shape/")) {
            return url;
        }
        const coloredUrl = new URL(url, window.location.origin);
        const htmlStyle = getHtmlStyle(this.document);
        for (const key of [...coloredUrl.searchParams.keys()]) {
            const match = key.match(/^c([1-5])$/);
            if (match) {
                coloredUrl.searchParams.set(
                    key,
                    getCSSVariableValue(`o-color-${match[1]}`, htmlStyle)
                );
            }
        }
        return coloredUrl.pathname + coloredUrl.search;
    }

    /**
     * As the media dialog: a private attachment is displayed with an access
     * token, for the readers who cannot access it (e.g. website visitors).
     *
     * @param {string} src
     * @param {Object} record the chosen attachment
     * @returns {Promise<string>}
     */
    async getAccessibleSrc(src, record) {
        if (record.public || record.url) {
            return src;
        }
        let accessToken = record.access_token;
        if (!accessToken) {
            [accessToken] = await this.services.orm.call("ir.attachment", "generate_access_token", [
                record.id,
            ]);
        }
        return `${src}?access_token=${encodeURIComponent(accessToken)}`;
    }

    /**
     * As the media dialog: the chosen media gets the classes and style of the
     * replaced one, and those of its kind (see `applyMediaClasses`).
     *
     * @param {HTMLElement} el the chosen media
     * @param {HTMLElement|null} mediaToReplace
     */
    applyMediaClasses(el, mediaToReplace) {
        const isVideo = el.classList.contains(VIDEO_CLASS);
        if (!isVideo && el.tagName !== "IMG") {
            // e.g. an embedded video: its component renders it
            return;
        }
        const Component = isVideo ? VideoSelector : ImageSelector;
        applyMediaClasses(el, {
            oldMediaNode: mediaToReplace,
            Component,
            otherComponents: [ImageSelector, VideoSelector, IconSelector, DocumentSelector].filter(
                (OtherComponent) => OtherComponent !== Component
            ),
        });
    }

    /**
     * @override
     * Opens the media manager, or the old media dialog with
     * `params.useOldMediaDialog`.
     */
    openMediaDialog(params = {}, editableEl = null) {
        if (params.useOldMediaDialog) {
            return super.openMediaDialog(params, editableEl);
        }
        return this.openMediaManager(params, editableEl);
    }

    /**
     * Opens the media manager to insert or replace media.
     *
     * @param {Object} [params]
     * @param {HTMLElement} [params.node] the media to replace
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType[]} [params.allowedMediaTypes]
     *      the kinds of media that can be chosen and imported (IMAGE_TYPE,
     *      VIDEO_TYPE), among the available ones. By default, the kind of the
     *      replaced media, the images for a custom `save` callback (e.g. of a
     *      builder option), or all the available ones.
     * @param {boolean} [params.multiSelect] whether several media can be
     *      chosen. By default, only when inserting media: not when a media is
     *      replaced or for a custom `save`, unless it sets `multiImages` (as
     *      with the media dialog).
     * @param {Object} [params.searchDefaults] the filters of the search view
     *      active by default, e.g. `{ my_media_filter: 1 }` (as the
     *      `search_default_*` keys of a context)
     * @param {boolean} [params.useMediaLibrary] whether the media of the
     *      external sources are listed for a searched text, see `useMediaLibrary`
     * @param {Object} [params.videoOptions] the options of the chosen videos
     *      (autoplay, loop, hideControls, ...), not set by the user then (e.g.
     *      a background video).
     * @param {Function} [params.save] called with the chosen element (their
     *      list with `multiSelect`), the chosen attachments, `undefined` (the
     *      tab of the media dialog) and the replaced media, instead of
     *      inserting the chosen media.
     * @param {HTMLElement} [editableEl] the editable of the edited record
     */
    openMediaManager(params = {}, editableEl = null) {
        const videoElementProviders = this.getResource("media_manager_video_element_providers");
        const recordInfo = this.getRecordInfo(editableEl);
        const availableMediaTypes = this.getAvailableMediaTypes();
        // A video is replaced by a video, an image by an image.
        const videoToReplace =
            availableMediaTypes.includes(VIDEO_TYPE) &&
            closestElement(params.node, VIDEO_ELEMENT_SELECTOR);
        let mediaToReplace = videoToReplace || params.node || null;
        let defaultMediaTypes = availableMediaTypes;
        if (videoToReplace) {
            defaultMediaTypes = [VIDEO_TYPE];
        } else if (mediaToReplace || params.save) {
            defaultMediaTypes = [IMAGE_TYPE];
        }
        const allowedMediaTypes = (params.allowedMediaTypes ?? defaultMediaTypes).filter((type) =>
            availableMediaTypes.includes(type)
        );
        const domain = Domain.and([
            this.getDomain(recordInfo),
            Domain.or(allowedMediaTypes.map((type) => this.getMediaTypeDomain(type))),
        ]).toList();
        // a custom `save` gets a single element, unless it asks for several
        // (`multiImages`, as with the media dialog)
        const multiSelect =
            params.multiSelect ?? params.multiImages ?? !(mediaToReplace || params.save);
        const dialogProps = getMediaManagerDialogProps(recordInfo);
        const searchDefaults = Object.entries(params.searchDefaults ?? {}).map(([name, value]) => [
            `search_default_${name}`,
            value,
        ]);
        return this.dependencies.dialog.addDialog(MediaManagerDialog, {
            ...dialogProps,
            context: { ...dialogProps.context, ...Object.fromEntries(searchDefaults) },
            domain,
            allowedMediaTypes,
            allowVideoFile: !!this.config.allowVideoFile,
            ...(this.config.onAttachmentChange && {
                onAttachmentChange: this.config.onAttachmentChange,
            }),
            multiSelect,
            useMediaLibrary: this.useMediaLibrary(recordInfo, params),
            onSelected: async (resIds, records) => {
                if (!records.length) {
                    return;
                }
                const elements = [];
                for (const record of records) {
                    const isVideoFile = VIDEO_FILE_MIMETYPES.includes(record.mimetype);
                    if (isVideoFile || VIDEO_URL_MIMETYPES.includes(record.mimetype)) {
                        const options =
                            params.videoOptions ??
                            (
                                await chooseVideoOptions(this.dependencies.dialog.addDialog, {
                                    url: record.url,
                                    isVideoFile,
                                })
                            )?.options;
                        if (!options) {
                            // the user discarded the options of this video
                            continue;
                        }
                        const videoEl = this.createVideoElement(videoElementProviders, {
                            url: record.url,
                            isVideoFile,
                            options,
                        });
                        if (videoEl) {
                            elements.push(videoEl);
                        }
                        continue;
                    }
                    const src = this.getThemeColoredUrl(record.image_src || record.local_url);
                    // as the media dialog: with the name of the file
                    const imageEl = await loadImage(src);
                    imageEl.src = await this.getAccessibleSrc(src, record);
                    imageEl.alt = record.display_name ?? "";
                    // linked to the edited record when it is saved, see
                    // `extractUnmappedAttachmentsIds`
                    imageEl.dataset.attachmentId = record.id;
                    elements.push(imageEl);
                }
                for (const el of elements) {
                    this.applyMediaClasses(el, mediaToReplace);
                }
                // as the media dialog: e.g. the image processing of the builder
                await this.triggerAsync("on_will_save_media_dialog_handlers", elements, {
                    node: mediaToReplace,
                });
                if (params.save) {
                    // same arguments as the media dialog (without its tab)
                    const selection = multiSelect ? elements : elements[0];
                    await params.save(selection, records, undefined, mediaToReplace);
                    return;
                }
                // in sequence: each media is inserted after the previous one
                for (const el of elements) {
                    await this.onSaveMediaDialog(el, { node: mediaToReplace });
                    mediaToReplace = null;
                }
            },
        });
    }

    /**
     * @param {media_manager_video_element_providers} providers
     * @param {{ url: string, isVideoFile?: boolean, options?: Object }} params
     * @returns {HTMLElement|undefined}
     */
    createVideoElement(providers, params) {
        for (const provider of providers) {
            const videoEl = provider(params);
            if (videoEl) {
                return videoEl;
            }
        }
    }
}

const mediaPluginIndex = MAIN_PLUGINS.indexOf(MediaPlugin);
if (mediaPluginIndex !== -1) {
    MAIN_PLUGINS.splice(mediaPluginIndex, 1, MediaManagerPlugin);
}
