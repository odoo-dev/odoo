import { KanbanRenderer, kanbanRendererProps } from "@web/views/kanban/kanban_renderer";
import { MediaManagerKanbanRecord } from "./kanban_record";
import { useService } from "@web/core/utils/hooks";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { IMAGE_EXTENSIONS, IMAGE_MIMETYPES } from "@html_editor/main/media/media_manager/helpers";
import { onPatched, signal, t, usePlugin, useProps } from "@odoo/owl";
import { useDebounced } from "@web/core/utils/timing";
import { _t } from "@web/core/l10n/translation";

export const MediaManagerKanbanRendererProps = {
    ...kanbanRendererProps,
    baseResModel: t.string(),
    baseResId: t.number().optional(),
};

export class MediaManagerKanbanRenderer extends KanbanRenderer {
    static template = "html_editor.MediaManagerKanbanRenderer";
    static components = {
        ...KanbanRenderer.components,
        KanbanRecord: MediaManagerKanbanRecord,
    };
    props = useProps(MediaManagerKanbanRendererProps);
    /** the `accept` attribute of the file input: the images, as the dropped files */
    acceptedFileTypes = IMAGE_MIMETYPES.join(",");
    fileInputRef = signal.ref();
    urlInputRef = signal.ref();

    setup() {
        super.setup();
        this.uploadService = useService("upload");
        this.notification = usePlugin(NotificationPlugin);
        this.state.isDraggingFile = false;

        this.debouncedValidateUrl = useDebounced(this.validateUrl, 500);
        // a link is being imported: the import button is disabled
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
     * @param {string} url
     * @returns {Promise<{ isValidUrl: boolean, isValidImageFormat: boolean }>}
     */
    async validateUrl(url) {
        const path = url.split("?")[0];
        const isValidUrl = isHttpUrl(path);
        const isValidImageFormat = isValidUrl && (await canLoadImage(path));
        return { isValidUrl, isValidImageFormat };
    }

    // -----------------
    // Import from URL :
    // -----------------

    get urlPlaceholder() {
        return _t("Image url...");
    }

    get urlWarningTitle() {
        return _t(
            "The URL does not seem to be a supported image. Try with: %s",
            IMAGE_EXTENSIONS.join(", ")
        );
    }

    /**
     * Display the url input, or import its link.
     */
    async importLinkClicked() {
        const inputEl = this.urlInputRef();
        if (this.state.showUrlInput) {
            inputEl.disabled = true;
            this.state.isUploadingUrl = true;
            try {
                await this.importUrl(inputEl.value);
            } finally {
                this.state.isUploadingUrl = false;
            }
        } else {
            this.state.showUrlInput = true;
            inputEl.disabled = false;
            this.focusUrlInput = true;
        }
    }

    /**
     * Import the link of the url input.
     *
     * @param {string} url
     */
    async importUrl(url) {
        const inputEl = this.urlInputRef();
        const { isValidUrl, isValidImageFormat } = await this.validateUrl(url);
        if (isValidImageFormat && isValidUrl) {
            await this.uploadFileFromUrl(url);
            this.state.showUrlInput = false;
            inputEl.value = "";
        } else {
            this.notification.add(_t("The provided URL is not valid."), {
                type: "danger",
                sticky: true,
            });
            inputEl.disabled = false;
        }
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
     * The attachments are linked to the edited record. Only images can be
     * uploaded for now.
     */
    get uploadData() {
        return {
            resModel: this.props.baseResModel,
            resId: this.props.baseResId,
            isImage: true,
        };
    }

    async uploadUrl(url) {
        await this.uploadService.uploadUrl(url, this.uploadData, this.onFileUploaded.bind(this));
    }

    async onUrlInput(ev) {
        this.state.isValidatingUrl = true;
        const { isValidUrl, isValidImageFormat } = await this.debouncedValidateUrl(ev.target.value);
        this.state.isValidMedia = isValidImageFormat;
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
        this.state.isDraggingFile = !!ev.dataTransfer?.types.includes("Files");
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

    onFileUploaded(_attachment) {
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
