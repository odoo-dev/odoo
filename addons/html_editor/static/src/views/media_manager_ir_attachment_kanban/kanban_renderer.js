import { KanbanRenderer, kanbanRendererProps } from "@web/views/kanban/kanban_renderer";
import { MediaManagerKanbanRecord } from "./kanban_record";
import { useBus, useService } from "@web/core/utils/hooks";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { ORM } from "@web/core/orm_plugin";
import {
    DOCUMENT_TYPE,
    IMAGE_TYPE,
    MEDIA_TYPES,
    VIDEO_TYPE,
} from "@html_editor/main/media/media_manager/helpers";
import { IMAGE_EXTENSIONS, IMAGE_MIMETYPES } from "@html_editor/utils/image";
import {
    getVideoMimetype,
    matchPlatformUrl,
    matchVideoUrl,
    PLATFORMS,
} from "@html_editor/main/media/video/video_providers";
import { VideoFile } from "@html_editor/main/media/video/providers/video_file";
import { onPatched, onWillStart, signal, t, usePlugin, useProps } from "@odoo/owl";
import { useDebounced } from "@web/core/utils/timing";
import { KeepLast } from "@web/core/utils/concurrency";
import { _t } from "@web/core/l10n/translation";
import { getExternalMediaSources, interleave } from "./external_media";

/** The filters of the search view toggled from the side panel (see media_manager_views.xml). */
const SIDE_PANEL_FILTERS = [
    "my_media_filter",
    "favorites_filter",
    "last_7_days_filter",
    "hide_documents_filter",
];

export const MediaManagerKanbanRendererProps = {
    ...kanbanRendererProps,
    baseResModel: t.string(),
    baseResId: t.number().optional(),
    // the kinds of media that can be imported: IMAGE_TYPE and DOCUMENT_TYPE
    // (upload, url), VIDEO_TYPE (url of a third party platform). Default: the
    // images.
    allowedMediaTypes: t.array(t.selection(MEDIA_TYPES)).optional(),
    // the url of a video file can also be imported as a video
    allowVideoFile: t.boolean().optional(),
    // list the results of the external sources (media library, Unsplash...)
    // after the attachments matching a searched text
    useMediaLibrary: t.boolean().optional(),
    // called with the chosen external media and the text they were found with
    onExternalSelectionChanged: t.function().optional(),
    // called with each uploaded attachment, as by the media dialog
    onAttachmentChange: t.function().optional(),
    // the xmlid of the tag set on the imported links
    urlMediaTag: t.string().optional(),
    // when a single media is expected: called with the imported one, instead
    // of listing it (not when several files are uploaded at once)
    onSingleMediaImported: t.function().optional(),
};

export class MediaManagerKanbanRenderer extends KanbanRenderer {
    static template = "html_editor.MediaManagerKanbanRenderer";
    static components = {
        ...KanbanRenderer.components,
        KanbanRecord: MediaManagerKanbanRecord,
    };
    props = useProps(MediaManagerKanbanRendererProps);
    // for the templates
    IMAGE_TYPE = IMAGE_TYPE;
    VIDEO_TYPE = VIDEO_TYPE;
    DOCUMENT_TYPE = DOCUMENT_TYPE;
    fileInputRef = signal.ref();
    urlInputRef = signal.ref();

    setup() {
        super.setup();
        this.uploadService = useService("upload");
        this.notification = usePlugin(NotificationPlugin);
        this.orm = usePlugin(ORM);
        this.state.mediaTags = [];
        onWillStart(() => this.loadMediaTags());
        useBus(this.env.model.bus, "MEDIA_TAGS_CHANGED", () => this.loadMediaTags());
        this.state.isDraggingFile = false;

        this.debouncedValidateUrl = useDebounced(this.validateUrl, 500);
        this.keepLastUrlValidation = new KeepLast();
        // the `accept` attribute of the file input: any file is a document
        this.acceptedFileTypes = this.canImport(DOCUMENT_TYPE) ? false : IMAGE_MIMETYPES.join(",");
        // the kind of link imported by the url input
        this.state.urlImportType =
            [IMAGE_TYPE, VIDEO_TYPE].find((type) => this.canImport(type)) ?? DOCUMENT_TYPE;
        // a link is being imported: the import buttons are disabled
        this.state.isUploadingUrl = false;
        // the url input is hidden until the next render, it can only be
        // focused once displayed
        this.focusUrlInput = false;
        onPatched(() => {
            if (this.focusUrlInput) {
                this.focusUrlInput = false;
                this.urlInputRef()?.focus();
            }
        });

        // the results of the external sources for the searched text
        this.state.externalMedia = [];
        this.state.externalErrors = [];
        this.state.selectedExternalMediaKeys = [];
        this.state.isFetchingExternalMedia = false;
        this.state.hasMoreExternalMedia = false;
        this.externalQuery = "";
        // the results received from each source: { count, hasMore }
        this.externalResults = {};
        this.keepLastExternalMedia = new KeepLast();
        // not awaited: the attachments are displayed without waiting for them
        onWillStart(() => {
            this.searchExternalMedia();
        });
        useBus(this.env.searchModel, "update", () => this.searchExternalMedia());
    }

    get showNoContentHelper() {
        return (
            super.showNoContentHelper &&
            !this.state.externalMedia.length &&
            !this.state.externalErrors.length
        );
    }

    /**
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} type
     * @returns {boolean}
     */
    canImport(type) {
        return (this.props.allowedMediaTypes ?? [IMAGE_TYPE]).includes(type);
    }

    /** @returns {boolean} whether files can be uploaded: the videos are only added by url */
    get canUpload() {
        return this.canImport(IMAGE_TYPE) || this.canImport(DOCUMENT_TYPE);
    }

    /**
     * @param {string} url
     * @returns {Promise<{ isValidUrl: boolean, isValidImageFormat: boolean, videoMatch: Object|null, isValidDocument: boolean }>}
     *      `videoMatch` is the provider of a video url (see `matchVideoUrl`),
     *      when the videos can be imported. Any other link is a document, only
     *      when one is imported: it is a mistake when importing an image.
     */
    async validateUrl(url) {
        const path = url.split("?")[0];
        const isValidUrl = isHttpUrl(path);
        const canImportVideo = isValidUrl && this.canImport(VIDEO_TYPE);
        // the video platforms urls are pages, not images
        let videoMatch = (canImportVideo && matchPlatformUrl(url)) || null;

        const isValidImageFormat =
            isValidUrl && !videoMatch && this.canImport(IMAGE_TYPE) && (await canLoadImage(url));
        if (canImportVideo && !videoMatch && !isValidImageFormat && this.props.allowVideoFile) {
            // checking a video file loads it, only done when it is no image
            videoMatch = await matchVideoUrl(url, { allowVideoFile: true });
        }
        const isValidDocument =
            isValidUrl &&
            !videoMatch &&
            !isValidImageFormat &&
            this.state.urlImportType === DOCUMENT_TYPE &&
            (await this.isDocumentUrl(url));
        return { isValidUrl, isValidImageFormat, videoMatch, isValidDocument };
    }

    /**
     * The images and the videos are not documents: they would not be listed
     * with them.
     *
     * @param {string} url
     * @returns {Promise<boolean>}
     */
    async isDocumentUrl(url) {
        // the server reads the type of the file from its url, not from a path
        if (!URL.canParse(url) || matchPlatformUrl(url)) {
            return false;
        }
        if (!this.canImport(IMAGE_TYPE) && (await canLoadImage(url))) {
            return false;
        }
        const { allowVideoFile } = this.props;
        return this.canImport(VIDEO_TYPE) || !(await matchVideoUrl(url, { allowVideoFile }));
    }

    // ---------------------
    // Side panel filters :
    // ---------------------

    /** @returns {Object[]} the filters of the search view toggled from the side panel */
    get sidePanelFilters() {
        return this.env.searchModel.getSearchItems((item) =>
            SIDE_PANEL_FILTERS.includes(item.name)
        );
    }

    toggleSidePanelFilter(filter) {
        this.env.searchModel.toggleSearchItem(filter.id);
    }

    /**
     * Switch off the filters and the tags of the side panel. The rest of the
     * search (e.g. a searched name, the filters set by default) is kept.
     */
    resetSidePanelFilters() {
        for (const filter of this.sidePanelFilters) {
            if (filter.isActive) {
                this.toggleSidePanelFilter(filter);
            }
        }
        this.setActiveMediaTags([]);
    }

    // ---------------
    // Tag switches :
    // ---------------

    async loadMediaTags() {
        this.state.mediaTags = await this.orm.searchRead(
            "html_editor.media.tag",
            [],
            ["name", "color"],
            { order: "name, id" }
        );
    }

    /**
     * @returns {Object[]} the filters of the tags switched on, see
     *      `setActiveMediaTags`
     */
    get activeMediaTagFilters() {
        const { query, searchItems } = this.env.searchModel;
        return query
            .map(({ searchItemId }) => searchItems[searchItemId])
            .filter((searchItem) => searchItem.mediaTagId);
    }

    /** @returns {number[]} the ids of the tags switched on */
    get activeMediaTagIds() {
        return this.activeMediaTagFilters.map((filter) => filter.mediaTagId);
    }

    toggleMediaTag(tag) {
        const activeTagIds = this.activeMediaTagIds;
        this.setActiveMediaTags(
            activeTagIds.includes(tag.id)
                ? activeTagIds.filter((id) => id !== tag.id)
                : [...activeTagIds, tag.id]
        );
    }

    /**
     * Replace the filters of the tags switched on by a group of filters of the
     * given tags: the media with any of them are listed, in a single facet.
     * The filters are hidden from the search menus.
     *
     * @param {number[]} tagIds
     */
    setActiveMediaTags(tagIds) {
        const searchModel = this.env.searchModel;
        const [activeFilter] = this.activeMediaTagFilters;
        if (activeFilter) {
            searchModel.deactivateGroup(activeFilter.groupId);
        }
        searchModel.createNewFilters(
            this.state.mediaTags
                .filter((tag) => tagIds.includes(tag.id))
                .map((tag) => ({
                    description: tag.name,
                    domain: `[("media_tag_ids", "in", [${tag.id}])]`,
                    invisible: "True",
                    mediaTagId: tag.id,
                }))
        );
    }

    // -----------------
    // External media :
    // -----------------

    /**
     * @returns {string} the text searched in the names of the media (the
     *      filters alone do not search the external sources)
     */
    get searchedText() {
        const { query, searchItems } = this.env.searchModel;
        return query
            .filter(
                ({ searchItemId, autocompleteValue }) =>
                    searchItems[searchItemId].type === "field" &&
                    searchItems[searchItemId].fieldName === "name" &&
                    typeof autocompleteValue?.value === "string"
            )
            .map(({ autocompleteValue }) => autocompleteValue.value.trim())
            .filter(Boolean)
            .join(" ");
    }

    /** Search the external sources, when the searched text changed. */
    async searchExternalMedia() {
        const query = this.props.useMediaLibrary ? this.searchedText : "";
        if (query === this.externalQuery) {
            return;
        }
        this.externalQuery = query;
        this.externalResults = {};
        this.state.externalMedia = [];
        this.state.externalErrors = [];
        this.state.hasMoreExternalMedia = false;
        this.setSelectedExternalMedia([]);
        if (query) {
            await this.loadExternalMedia();
        } else {
            // forget the search in progress
            this.keepLastExternalMedia.add(Promise.resolve());
            this.state.isFetchingExternalMedia = false;
        }
    }

    /**
     * Load the next results of the sources which have more, after those
     * already listed.
     */
    async loadExternalMedia() {
        const query = this.externalQuery;
        const sources = getExternalMediaSources().filter(
            ([name]) => this.externalResults[name]?.hasMore ?? true
        );
        this.state.isFetchingExternalMedia = true;
        const results = await this.keepLastExternalMedia.add(
            Promise.all(
                sources.map(async ([name, source]) => {
                    const offset = this.externalResults[name]?.count ?? 0;
                    try {
                        return [
                            name,
                            await source.search(query, offset, {
                                env: this.env,
                                reload: () => this.reloadExternalMedia(),
                            }),
                        ];
                    } catch {
                        return [name, { media: [], hasMore: false }];
                    }
                })
            )
        );
        // (not reached when another search started meanwhile)
        const newMedia = [];
        // a source can send the same media twice (e.g. Unsplash)
        const keys = new Set(
            this.state.externalMedia.map((media) => this.getExternalMediaKey(media))
        );
        for (const [name, { media, hasMore, error }] of results) {
            if (error) {
                this.state.externalErrors.push({ source: name, ...error });
            }
            this.externalResults[name] = {
                // with the duplicates: the offset of the next results
                count: (this.externalResults[name]?.count ?? 0) + media.length,
                hasMore: !error && hasMore,
            };
            newMedia.push(
                media.filter((item) => {
                    const key = this.getExternalMediaKey(item);
                    const isNew = !keys.has(key);
                    keys.add(key);
                    return isNew;
                })
            );
        }
        this.state.externalMedia.push(...interleave(newMedia));
        this.state.hasMoreExternalMedia = Object.values(this.externalResults).some(
            (result) => result.hasMore
        );
        this.state.isFetchingExternalMedia = false;
    }

    /** Search the external sources again, e.g. once one of them is set up. */
    async reloadExternalMedia() {
        this.externalQuery = "";
        await this.searchExternalMedia();
    }

    /** @param {import("./external_media").ExternalMedia} media */
    getExternalMediaKey(media) {
        return `${media.source}_${media.id}`;
    }

    /** @param {import("./external_media").ExternalMedia} media */
    isExternalMediaSelected(media) {
        return this.state.selectedExternalMediaKeys.includes(this.getExternalMediaKey(media));
    }

    /** @param {import("./external_media").ExternalMedia} media */
    toggleExternalMedia(media) {
        const key = this.getExternalMediaKey(media);
        const keys = this.state.selectedExternalMediaKeys;
        this.setSelectedExternalMedia(
            keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key]
        );
    }

    /**
     * @param {KeyboardEvent} ev
     * @param {import("./external_media").ExternalMedia} media
     */
    onExternalMediaKeydown(ev, media) {
        if (ev.key === "Enter") {
            this.toggleExternalMedia(media);
        }
    }

    /** @param {string[]} keys */
    setSelectedExternalMedia(keys) {
        this.state.selectedExternalMediaKeys = keys;
        const media = this.state.externalMedia.filter((item) =>
            keys.includes(this.getExternalMediaKey(item))
        );
        this.props.onExternalSelectionChanged?.(media, this.externalQuery);
    }

    // -----------------
    // Import from URL :
    // -----------------

    get urlPlaceholder() {
        return {
            [IMAGE_TYPE]: _t("Image url..."),
            [VIDEO_TYPE]: _t("Video url..."),
            [DOCUMENT_TYPE]: _t("Document url..."),
        }[this.state.urlImportType];
    }

    get urlWarningTitle() {
        if (this.state.urlImportType === VIDEO_TYPE && this.props.allowVideoFile) {
            return _t(
                "The URL does not seem to be a video file or a video of a supported platform: %s",
                Object.values(PLATFORMS)
                    .map((platform) => platform.name)
                    .join(", ")
            );
        }
        if (this.state.urlImportType === VIDEO_TYPE) {
            return _t(
                "The URL does not seem to be a video of a supported platform: %s",
                Object.values(PLATFORMS)
                    .map((platform) => platform.name)
                    .join(", ")
            );
        }
        if (this.state.urlImportType === DOCUMENT_TYPE) {
            return _t("The URL does not seem to be a document.");
        }
        return _t(
            "The URL does not seem to be a supported image. Try with: %s",
            IMAGE_EXTENSIONS.join(", ")
        );
    }

    /**
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} type
     * @returns {boolean} whether the url input is displayed to import this kind of link
     */
    isImportingUrl(type) {
        return this.state.showUrlInput && this.state.urlImportType === type;
    }

    /**
     * Display the url input, or import its link. The images and the videos are
     * accepted whatever the button, the documents only with their own.
     *
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} [type]
     */
    async importLinkClicked(type = IMAGE_TYPE) {
        if (this.isImportingUrl(type)) {
            this.state.isUrlInputDisabled = true;
            this.state.isUploadingUrl = true;
            try {
                await this.importUrl(this.state.urlInput ?? "");
            } finally {
                this.state.isUploadingUrl = false;
                this.state.isUrlInputDisabled = false;
            }
        } else {
            this.state.showUrlInput = true;
            this.state.urlImportType = type;
            this.state.isUrlInputDisabled = false;
            this.focusUrlInput = true;
            if (this.state.urlInput) {
                // the link may be valid for this kind only
                this.updateUrlStatus(this.state.urlInput);
            }
        }
    }

    /**
     * Import the link of the url input.
     *
     * @param {string} url
     */
    async importUrl(url) {
        const { isValidUrl, isValidImageFormat, videoMatch, isValidDocument } =
            await this.validateUrl(url);
        if (videoMatch) {
            await this.uploadVideoUrl(url, videoMatch);
            this.closeUrlInput();
        } else if (isValidImageFormat && isValidUrl) {
            await this.uploadFileFromUrl(url);
            this.closeUrlInput();
        } else if (isValidDocument) {
            const { resModel, resId } = this.uploadData;
            await this.uploadService.uploadUrl(
                url,
                { resModel, resId, mediaTag: this.props.urlMediaTag },
                this.onFileUploaded.bind(this)
            );
            this.closeUrlInput();
        } else {
            this.notification.add(_t("The provided URL is not valid."), {
                type: "danger",
                sticky: true,
            });
        }
    }

    /** Hide the url input, emptied for the next link. */
    closeUrlInput() {
        this.state.showUrlInput = false;
        this.state.urlInput = "";
    }

    async uploadFileFromUrl(url) {
        let blob;
        try {
            blob = await (await fetch(url)).blob();
        } catch {
            // The raw bytes can't be fetched (e.g. from another domain): store
            // the url itself, if it works from an image.
            if (await canLoadImage(url)) {
                await this.uploadUrl(url);
            } else {
                this.notification.add(_t("An error occurred while fetching the entered URL."), {
                    type: "danger",
                    sticky: true,
                });
            }
            return;
        }
        blob.id = new Date().getTime();
        blob.name = new URL(url, window.location.href).pathname.split("/").findLast((s) => s);
        await this.uploadFiles([blob], this.uploadData);
    }

    /**
     * The edited record, the uploaded attachments are linked to: none when it
     * is not saved yet (see `getBaseResId`).
     */
    get uploadResId() {
        return this.props.baseResId > 0 ? this.props.baseResId : false;
    }

    /** The uploaded images are linked to the edited record. */
    get uploadData() {
        return {
            resModel: this.props.baseResModel,
            resId: this.uploadResId,
            isImage: true,
        };
    }

    async uploadUrl(url) {
        await this.uploadService.uploadUrl(
            url,
            { ...this.uploadData, isMedia: true, mediaTag: this.props.urlMediaTag },
            this.onFileUploaded.bind(this)
        );
    }

    /**
     * Store the url of a video: the platform of a platform's video is given by
     * the mimetype, that of a video file is guessed from its url (see
     * `attachment_create`).
     *
     * @param {string} url
     * @param {{ provider: typeof VIDEO_PROVIDERS[string], urlMatch: Array }} videoMatch
     */
    async uploadVideoUrl(url, { provider, urlMatch }) {
        if (provider === VideoFile) {
            await this.uploadUrl(url);
            return;
        }
        const { videoId } = provider.getVideoUrlData(urlMatch);
        const uploadData = {
            resModel: this.props.baseResModel,
            resId: this.uploadResId,
            name: videoId ? `${provider.name} - ${videoId}` : provider.name,
            mimetype: getVideoMimetype(provider),
            mediaTag: this.props.urlMediaTag,
        };
        await this.uploadService.uploadUrl(url, uploadData, this.onFileUploaded.bind(this));
    }

    onUrlInput(ev) {
        return this.updateUrlStatus(ev.target.value);
    }

    /** @param {string} url */
    async updateUrlStatus(url) {
        this.state.isValidatingUrl = true;
        const { isValidUrl, isValidImageFormat, videoMatch, isValidDocument } =
            await this.keepLastUrlValidation.add(this.debouncedValidateUrl(url));
        this.state.isValidMedia = isValidImageFormat || !!videoMatch || isValidDocument;
        this.state.isValidUrl = isValidUrl;
        this.state.isValidatingUrl = false;
    }

    // --------------
    // Upload files :
    // --------------

    async uploadFileClicked() {
        this.fileInputRef().click();
    }

    async onFileInputChanged(ev) {
        const fileInputEl = ev.target;
        const inputFiles = fileInputEl.files;
        if (!inputFiles.length) {
            return;
        }
        await this.uploadMediaFiles([...inputFiles]);
        fileInputEl.value = "";
    }

    /**
     * Only the files can be dropped, not the elements or links dragged from
     * the page (e.g. the image of a card).
     */
    uploadDragEnter(ev) {
        this.state.isDraggingFile = this.canUpload && !!ev.dataTransfer?.types.includes("Files");
    }

    uploadDragLeave() {
        this.state.isDraggingFile = false;
    }

    uploadDrop(ev) {
        this.state.isDraggingFile = false;
        const files = [...ev.dataTransfer.items]
            // the other items (text, html, ...) have no file
            .filter((item) => item.kind === "file")
            .map((item) => item.getAsFile())
            .filter(
                (file) =>
                    file && (this.canImport(DOCUMENT_TYPE) || IMAGE_MIMETYPES.includes(file.type))
            );
        if (files.length) {
            this.uploadMediaFiles(files);
        }
    }

    /**
     * Upload the files as images or documents, depending on their type.
     *
     * @param {File[]} files
     */
    async uploadMediaFiles(files) {
        const isImage = (file) =>
            !this.canImport(DOCUMENT_TYPE) || IMAGE_MIMETYPES.includes(file.type);
        const images = files.filter(isImage);
        const documents = files.filter((file) => !isImage(file));
        const isAlone = files.length === 1;
        if (images.length && this.canImport(IMAGE_TYPE)) {
            await this.uploadFiles(images, this.uploadData, { isAlone });
        } else if (images.length) {
            this.notification.add(
                _t(
                    "The images cannot be used as documents: %s",
                    images.map((file) => file.name).join(", ")
                ),
                { type: "warning" }
            );
        }
        if (documents.length) {
            await this.uploadFiles(documents, { ...this.uploadData, isImage: false }, { isAlone });
        }
    }

    /**
     * @param {(File|Blob)[]} files
     * @param {Object} uploadData see `uploadData`
     * @param {{ isAlone?: boolean }} [options] see `onFileUploaded`
     */
    async uploadFiles(files, uploadData, options) {
        await this.uploadService.uploadFiles(files, uploadData, (attachment) =>
            this.onFileUploaded(attachment, options)
        );
    }

    /**
     * @param {Object} attachment
     * @param {Object} [options]
     * @param {boolean} [options.isAlone] false when it is imported with others
     */
    onFileUploaded(attachment, { isAlone = true } = {}) {
        this.props.onAttachmentChange?.(attachment);
        if (isAlone && this.props.onSingleMediaImported) {
            return this.props.onSingleMediaImported(attachment);
        }
        return this.env.model.load();
    }
}

/**
 * @param {string} src
 * @returns {Promise<boolean>} whether an image can be loaded from this source
 */
function canLoadImage(src) {
    return new Promise((resolve) => {
        const imageEl = new Image();
        imageEl.onload = () => resolve(true);
        imageEl.onerror = () => resolve(false);
        imageEl.src = src;
    });
}

/**
 * Whether the url is an http(s) url, or a path on the current domain.
 *
 * @param {string} url
 * @returns {boolean}
 */
function isHttpUrl(url) {
    if (url.startsWith("/") && !url.startsWith("//")) {
        return url.length > 1;
    }
    return URL.canParse(url) && ["http:", "https:"].includes(new URL(url).protocol);
}
