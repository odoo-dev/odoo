import { KanbanRenderer, kanbanRendererProps } from "@web/views/kanban/kanban_renderer";
import { MediaManagerKanbanRecord } from "./kanban_record";
import { useBus, useService } from "@web/core/utils/hooks";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { ORM } from "@web/core/orm_plugin";
import {
    IMAGE_EXTENSIONS,
    IMAGE_MIMETYPES,
    IMAGE_TYPE,
    MEDIA_TYPES,
    VIDEO_TYPE,
} from "@html_editor/main/media/media_manager/helpers";
import {
    getVideoMimetype,
    matchPlatformUrl,
    PLATFORMS,
} from "@html_editor/main/media/video/video_providers";
import { onPatched, onWillStart, signal, t, usePlugin, useProps } from "@odoo/owl";
import { useDebounced } from "@web/core/utils/timing";
import { _t } from "@web/core/l10n/translation";

/** The filters of the search view toggled from the side panel (see media_manager_views.xml). */
const SIDE_PANEL_FILTERS = ["my_media_filter", "favorites_filter", "last_7_days_filter"];

export const MediaManagerKanbanRendererProps = {
    ...kanbanRendererProps,
    baseResModel: t.string(),
    baseResId: t.number().optional(),
    // the kinds of media that can be imported: IMAGE_TYPE (upload, url) and
    // VIDEO_TYPE (url of a third party platform). Default: the images.
    allowedMediaTypes: t.array(t.selection(MEDIA_TYPES)).optional(),
    // called with each uploaded attachment, as by the media dialog
    onAttachmentChange: t.function().optional(),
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
    /** the `accept` attribute of the file input: the images, as the dropped files */
    acceptedFileTypes = IMAGE_MIMETYPES.join(",");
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
        // the kind of link imported by the url input: IMAGE_TYPE or VIDEO_TYPE
        this.state.urlImportType = this.canImport(IMAGE_TYPE) ? IMAGE_TYPE : VIDEO_TYPE;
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
    }

    /**
     * @param {import("@html_editor/main/media/media_manager/helpers").MediaType} type
     * @returns {boolean}
     */
    canImport(type) {
        return (this.props.allowedMediaTypes ?? [IMAGE_TYPE]).includes(type);
    }

    /**
     * @param {string} url
     * @returns {Promise<{ isValidUrl: boolean, isValidImageFormat: boolean, videoMatch: Object|null }>}
     *      `videoMatch` is the platform of a video url (see `matchPlatformUrl`),
     *      when the videos can be imported
     */
    async validateUrl(url) {
        const path = url.split("?")[0];
        const isValidUrl = isHttpUrl(path);
        // the video platforms urls are pages, not images
        const videoMatch =
            (isValidUrl && this.canImport(VIDEO_TYPE) && matchPlatformUrl(url)) || null;

        const isValidImageFormat =
            isValidUrl && !videoMatch && this.canImport(IMAGE_TYPE) && (await canLoadImage(path));
        return { isValidUrl, isValidImageFormat, videoMatch };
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
    // Import from URL :
    // -----------------

    get urlPlaceholder() {
        return this.state.urlImportType === VIDEO_TYPE ? _t("Video url...") : _t("Image url...");
    }

    get urlWarningTitle() {
        if (this.state.urlImportType === VIDEO_TYPE) {
            return _t(
                "The URL does not seem to be a video of a supported platform: %s",
                Object.values(PLATFORMS)
                    .map((platform) => platform.name)
                    .join(", ")
            );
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
     * Display the url input, or import its link. Both kinds of link are
     * accepted whatever the button: the type only adapts the input.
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
        }
    }

    /**
     * Import the link of the url input: an image or a video.
     *
     * @param {string} url
     */
    async importUrl(url) {
        const { isValidUrl, isValidImageFormat, videoMatch } = await this.validateUrl(url);
        if (videoMatch) {
            await this.uploadVideoUrl(url, videoMatch);
            this.closeUrlInput();
        } else if (isValidImageFormat && isValidUrl) {
            await this.uploadFileFromUrl(url);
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
        await this.uploadFiles([blob]);
    }

    /**
     * The edited record, the uploaded attachments are linked to: none when it
     * is not saved yet (see `getBaseResId`).
     */
    get uploadResId() {
        return this.props.baseResId > 0 ? this.props.baseResId : false;
    }

    /**
     * The attachments are linked to the edited record. Only images can be
     * uploaded for now.
     */
    get uploadData() {
        return {
            resModel: this.props.baseResModel,
            resId: this.uploadResId,
            isImage: true,
        };
    }

    async uploadUrl(url) {
        await this.uploadService.uploadUrl(url, this.uploadData, this.onFileUploaded.bind(this));
    }

    /**
     * Store the url of a platform's video, the platform being given by the
     * mimetype.
     *
     * @param {string} url
     * @param {{ provider: typeof PLATFORMS[string], urlMatch: Array }} videoMatch
     */
    async uploadVideoUrl(url, { provider, urlMatch }) {
        const { videoId } = provider.getVideoUrlData(urlMatch);
        const uploadData = {
            resModel: this.props.baseResModel,
            resId: this.uploadResId,
            name: videoId ? `${provider.name} - ${videoId}` : provider.name,
            mimetype: getVideoMimetype(provider),
        };
        await this.uploadService.uploadUrl(url, uploadData, this.onFileUploaded.bind(this));
    }

    async onUrlInput(ev) {
        this.state.isValidatingUrl = true;
        const { isValidUrl, isValidImageFormat, videoMatch } = await this.debouncedValidateUrl(
            ev.target.value
        );
        this.state.isValidMedia = isValidImageFormat || !!videoMatch;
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
        await this.uploadFiles(inputFiles);
        fileInputEl.value = "";
    }

    /**
     * Only the files can be dropped, not the elements or links dragged from
     * the page (e.g. the image of a card).
     */
    uploadDragEnter(ev) {
        this.state.isDraggingFile =
            this.canImport(IMAGE_TYPE) && !!ev.dataTransfer?.types.includes("Files");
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
            // todo: add a way to configure the accepted file type ?
            .filter((file) => file && IMAGE_MIMETYPES.includes(file.type));
        if (files.length) {
            this.uploadFiles(files);
        }
    }

    async uploadFiles(files) {
        await this.uploadService.uploadFiles(
            files,
            this.uploadData,
            this.onFileUploaded.bind(this)
        );
    }

    onFileUploaded(attachment) {
        this.props.onAttachmentChange?.(attachment);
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
