import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import {
    DOCUMENTS_DOMAIN,
    getRecordDomain,
    IMAGES_DOMAIN,
    VIDEO_FILES_DOMAIN,
    VIDEOS_DOMAIN,
} from "@html_editor/main/media/media_manager/domain_helper";
import {
    matchKnownVideoUrl,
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
import { getThemeColoredUrl, IMAGE_MIMETYPES, isSrcCorsProtected } from "@html_editor/utils/image";
import {
    DOCUMENT_TYPE,
    IMAGE_TYPE,
    VIDEO_TYPE,
} from "@html_editor/main/media/media_manager/helpers";
import {
    getBaseResId,
    getMediaManagerDialogProps,
    MediaManagerDialog,
} from "./media_manager_dialog";

/** The media of each kind, see `allowedMediaTypes` of `openMediaManager`. */
const MEDIA_TYPE_DOMAINS = {
    [IMAGE_TYPE]: IMAGES_DOMAIN,
    [VIDEO_TYPE]: VIDEOS_DOMAIN,
    [DOCUMENT_TYPE]: DOCUMENTS_DOMAIN,
};

const MEDIA_TYPE_LABELS = {
    [IMAGE_TYPE]: _t("Images"),
    [VIDEO_TYPE]: _t("Videos"),
    [DOCUMENT_TYPE]: _t("Documents"),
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
 * @typedef {((attachment: Object) => HTMLElement|undefined)[]} media_manager_document_element_providers
 * Build the element of a document chosen in the media manager (see
 * FilePlugin). The documents are only listed when there is a provider.
 */

/**
 * Opens the media manager instead of the media dialog. The media manager relies
 * on backend views (SelectCreateDialog, kanban view), so this plugin is only
 * part of the backend assets: the editors of the frontend keep the MediaPlugin.
 */
export class MediaManagerPlugin extends MediaPlugin {
    resources = {
        ...this.resources,
        user_commands: this.resources.user_commands.map((command) =>
            command.id === "insertMedia"
                ? {
                      ...command,
                      description: this.getInsertMediaDescription(),
                  }
                : command
        ),
    };

    /** @returns {import("plugins").TranslatedString} */
    getInsertMediaDescription() {
        const { allowVideo, allowFile, allowMediaDocuments } = this.config;
        if (allowFile && allowMediaDocuments) {
            return allowVideo
                ? _t("Insert image, video or document")
                : _t("Insert image or document");
        }
        return allowVideo ? _t("Insert image or video") : _t("Insert image");
    }

    /** @override the media manager has no icons */
    getMediaKeywords() {
        return this.getAvailableMediaTypes().map((type) => MEDIA_TYPE_LABELS[type]);
    }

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
     * The media of a kind: the videos are those of the platforms. The links of
     * video files are videos when the editor allows them (`allowVideoFile`),
     * documents otherwise.
     *
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} type
     * @returns {Array}
     */
    getMediaTypeDomain(type) {
        if (type === (this.config.allowVideoFile ? VIDEO_TYPE : DOCUMENT_TYPE)) {
            return Domain.or([MEDIA_TYPE_DOMAINS[type], VIDEO_FILES_DOMAIN]).toList();
        }
        return MEDIA_TYPE_DOMAINS[type];
    }

    /**
     * @param {Object} record the chosen attachment
     * @returns {import("@html_editor/main/media/media_manager/helpers").MediaType}
     *      the kind it is listed with, see `getMediaTypeDomain`
     */
    getMediaType({ type, mimetype }) {
        if (IMAGE_MIMETYPES.includes(mimetype)) {
            return IMAGE_TYPE;
        }
        const isVideo =
            type === "url" &&
            (VIDEO_URL_MIMETYPES.includes(mimetype) ||
                (this.config.allowVideoFile && VIDEO_FILE_MIMETYPES.includes(mimetype)));
        return isVideo ? VIDEO_TYPE : DOCUMENT_TYPE;
    }

    /**
     * The kinds of media the media manager can list and import here: the
     * images when the editor allows them, and the videos and documents when
     * it can insert them.
     *
     * @returns {import("@html_editor/main/media/media_manager/helpers").MediaType[]}
     */
    getAvailableMediaTypes() {
        const mediaTypes = this.config.allowImage ? [IMAGE_TYPE] : [];
        if (this.getResource("media_manager_video_element_providers").length) {
            mediaTypes.push(VIDEO_TYPE);
        }
        if (this.getResource("media_manager_document_element_providers").length) {
            mediaTypes.push(DOCUMENT_TYPE);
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
     * As the media dialog: the private attachments are displayed with an
     * access token, for the readers who cannot access them (e.g. website
     * visitors).
     *
     * @param {Object[]} records the chosen attachments
     * @returns {Promise<Map<number, string>>} the tokens by attachment id
     */
    async getAccessTokens(records) {
        const privateRecords = records.filter((record) => {
            const type = this.getMediaType(record);
            // the links of the images are used as is, those of the documents
            // are read from their attachment
            return (
                !record.public && (type === DOCUMENT_TYPE || (type === IMAGE_TYPE && !record.url))
            );
        });
        const tokens = new Map(privateRecords.map((record) => [record.id, record.access_token]));
        const missingIds = [...tokens.keys()].filter((id) => !tokens.get(id));
        if (missingIds.length) {
            const newTokens = await this.services.orm.call(
                "ir.attachment",
                "generate_access_token",
                [missingIds]
            );
            missingIds.forEach((id, index) => tokens.set(id, newTokens[index]));
        }
        return tokens;
    }

    /**
     * @param {Object} record the chosen attachment
     * @param {Object} params
     * @param {string} [params.accessToken]
     * @param {boolean} params.isImageField whether the image is the value of a field
     * @returns {Promise<HTMLImageElement|undefined>} undefined if the image
     *      cannot be used, the user is notified
     */
    async createImageElement(record, { accessToken, isImageField }) {
        const src = getThemeColoredUrl(record.image_src || record.local_url, this.document);
        if (isImageField && record.mimetype === "image/webp" && (await isSrcCorsProtected(src))) {
            // no jpeg variant can be made of it, which the reports need
            this.notifyUnusableMedia(
                _t(
                    "You can not replace a field by this image. If you want to use this image, first save it on your computer and then upload it here."
                )
            );
            return;
        }
        let imageEl;
        try {
            imageEl = await loadImage(src);
        } catch {
            this.notifyUnusableMedia(
                _t('The image "%s" could not be loaded.', record.display_name ?? "")
            );
            return;
        }
        imageEl.src = accessToken ? `${src}?access_token=${encodeURIComponent(accessToken)}` : src;
        // as the media dialog: not the name of the file, which describes nothing
        imageEl.alt = record.description || "";
        // linked to the edited record when it is saved, see
        // `extractUnmappedAttachmentsIds`
        imageEl.dataset.attachmentId = record.id;
        return imageEl;
    }

    /**
     * @param {Object} record the chosen attachment
     * @param {Object} [videoOptions] chosen by the user if not given
     * @returns {Promise<HTMLElement|undefined>} undefined if the user discarded
     *      the options, or if the video cannot be used (the user is notified)
     */
    async createVideoElement({ url, mimetype, display_name }, videoOptions) {
        const isVideoFile = VIDEO_FILE_MIMETYPES.includes(mimetype);
        if (!matchKnownVideoUrl(url, { isVideoFile })) {
            this.notifyUnusableMedia(
                _t('The link of the video "%s" is not supported.', display_name ?? "")
            );
            return;
        }
        const { addDialog } = this.dependencies.dialog;
        const options =
            videoOptions ?? (await chooseVideoOptions(addDialog, { url, isVideoFile }))?.options;
        if (!options) {
            return;
        }
        for (const provider of this.getResource("media_manager_video_element_providers")) {
            const videoEl = provider({ url, isVideoFile, options });
            if (videoEl) {
                return videoEl;
            }
        }
    }

    /**
     * @param {Object} record the chosen attachment
     * @param {string} [accessToken]
     * @returns {HTMLElement|undefined}
     */
    createDocumentElement(record, accessToken) {
        const attachment = { ...record, access_token: accessToken };
        for (const provider of this.getResource("media_manager_document_element_providers")) {
            const documentEl = provider(attachment);
            if (documentEl) {
                return documentEl;
            }
        }
    }

    /** @param {string} message */
    notifyUnusableMedia(message) {
        this.services.notification.add(message, { type: "danger", sticky: true });
    }

    /**
     * As the media dialog: the chosen media gets the classes and style of the
     * replaced one, and those of its kind (see `applyMediaClasses`).
     *
     * @param {HTMLElement} el the chosen media
     * @param {HTMLElement|null} mediaToReplace
     */
    inheritMediaClasses(el, mediaToReplace) {
        let Component;
        if (el.classList.contains(VIDEO_CLASS)) {
            Component = VideoSelector;
        } else if (el.classList.contains("o_file_box")) {
            Component = DocumentSelector;
        } else if (el.tagName === "IMG") {
            Component = ImageSelector;
        } else {
            // e.g. an embedded video: its component renders it
            return;
        }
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
     *      VIDEO_TYPE, DOCUMENT_TYPE), among the available ones. By default, the kind of the
     *      replaced media, the images for a custom `save` callback (e.g. of a
     *      builder option), or all the available ones.
     * @param {boolean} [params.multiSelect] whether several media can be
     *      chosen. By default, only when inserting media: not when a media is
     *      replaced or for a custom `save`.
     * @param {Object} [params.searchDefaults] the filters of the search view
     *      active by default, e.g. `{ my_media_filter: 1 }` (as the
     *      `search_default_*` keys of a context)
     * @param {string} [params.urlMediaTag] the xmlid of the tag set on the
     *      imported links, e.g. the tag of the filter of `searchDefaults`
     * @param {boolean} [params.useMediaLibrary] whether the media of the
     *      external sources are listed for a searched text, see `useMediaLibrary`
     * @param {Object} [params.videoOptions] the options of the chosen videos
     *      (autoplay, loop, hideControls, ...), not set by the user then (e.g.
     *      a background video).
     * @param {boolean} [params.addFieldImage] whether the chosen image becomes
     *      the value of an image field
     * @param {Function} [params.save] called with the chosen element (their
     *      list with `multiSelect`), the chosen attachments, `undefined` (the
     *      tab of the media dialog) and the replaced media, instead of
     *      inserting the chosen media.
     * @param {HTMLElement} [editableEl] the editable of the edited record
     * @returns {Promise<void>} resolved once the media manager is closed, or
     *      right away when none of the kinds of media is available
     */
    openMediaManager(params = {}, editableEl = null) {
        const recordInfo = this.getRecordInfo(editableEl);
        const availableMediaTypes = this.getAvailableMediaTypes();
        // A media is replaced by a media of the same kind.
        const videoToReplace =
            availableMediaTypes.includes(VIDEO_TYPE) &&
            closestElement(params.node, VIDEO_ELEMENT_SELECTOR);
        const documentToReplace = closestElement(params.node, ".o_file_box");
        let mediaToReplace = videoToReplace || documentToReplace || params.node || null;
        let defaultMediaTypes = availableMediaTypes;
        if (videoToReplace) {
            defaultMediaTypes = [VIDEO_TYPE];
        } else if (documentToReplace) {
            defaultMediaTypes = [DOCUMENT_TYPE];
        } else if (mediaToReplace || params.save) {
            defaultMediaTypes = [IMAGE_TYPE];
        }
        const allowedMediaTypes = (params.allowedMediaTypes ?? defaultMediaTypes).filter((type) =>
            availableMediaTypes.includes(type)
        );
        if (!allowedMediaTypes.length) {
            return Promise.resolve();
        }
        const domain = Domain.and([
            this.getDomain(recordInfo),
            Domain.or(allowedMediaTypes.map((type) => this.getMediaTypeDomain(type))),
        ]).toList();
        const multiSelect = params.multiSelect ?? !(mediaToReplace || params.save);
        const isImageField = !!(
            params.addFieldImage || mediaToReplace?.closest("[data-oe-type=image]")
        );
        const dialogProps = getMediaManagerDialogProps(recordInfo);
        const searchDefaults = Object.entries(params.searchDefaults ?? {}).map(([name, value]) => [
            `search_default_${name}`,
            value,
        ]);
        return this.dependencies.dialog.addDialog(MediaManagerDialog, {
            ...dialogProps,
            context: {
                ...dialogProps.context,
                // the filter hiding the documents is only of use among other media
                media_manager_can_hide_documents:
                    allowedMediaTypes.length > 1 && allowedMediaTypes.includes(DOCUMENT_TYPE),
                ...Object.fromEntries(searchDefaults),
            },
            domain,
            allowedMediaTypes,
            allowVideoFile: !!this.config.allowVideoFile,
            ...(this.config.onAttachmentChange && {
                onAttachmentChange: this.config.onAttachmentChange,
            }),
            ...(params.urlMediaTag && { urlMediaTag: params.urlMediaTag }),
            multiSelect,
            // the external sources only have images
            useMediaLibrary:
                allowedMediaTypes.includes(IMAGE_TYPE) && this.useMediaLibrary(recordInfo, params),
            onSelected: async (resIds, records) => {
                if (!records.length) {
                    return;
                }
                const accessTokens = await this.getAccessTokens(records);
                const elements = [];
                const usedRecords = [];
                for (const record of records) {
                    const type = this.getMediaType(record);
                    const accessToken = accessTokens.get(record.id);
                    let el;
                    if (type === VIDEO_TYPE) {
                        el = await this.createVideoElement(record, params.videoOptions);
                    } else if (type === DOCUMENT_TYPE) {
                        el = this.createDocumentElement(record, accessToken);
                    } else {
                        el = await this.createImageElement(record, { accessToken, isImageField });
                    }
                    if (el) {
                        elements.push(el);
                        usedRecords.push(record);
                    }
                }
                if (!elements.length) {
                    return;
                }
                for (const el of elements) {
                    this.inheritMediaClasses(el, mediaToReplace);
                }
                // as the media dialog: e.g. the image processing of the builder
                await this.triggerAsync("on_will_save_media_dialog_handlers", elements, {
                    node: mediaToReplace,
                });
                if (params.save) {
                    // same arguments as the media dialog (without its tab)
                    const selection = multiSelect ? elements : elements[0];
                    await params.save(selection, usedRecords, undefined, mediaToReplace);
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
}

const mediaPluginIndex = MAIN_PLUGINS.indexOf(MediaPlugin);
if (mediaPluginIndex !== -1) {
    MAIN_PLUGINS.splice(mediaPluginIndex, 1, MediaManagerPlugin);
}
