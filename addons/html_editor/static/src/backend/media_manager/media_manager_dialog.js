import { _t } from "@web/core/l10n/translation";
import { omit } from "@web/core/utils/objects";
import { getRecordDomain } from "@html_editor/main/media/media_manager/domain_helper";
import { IMAGE_TYPE, MEDIA_TYPES } from "@html_editor/main/media/media_manager/helpers";
import { saveExternalMedia } from "@html_editor/views/media_manager_ir_attachment_kanban/external_media";

import {
    SelectCreateDialog,
    selectCreateDialogProps,
} from "@web/views/view_dialogs/select_create_dialog";
import { t, useProps } from "@odoo/owl";

export const mediaManagerDialogProps = {
    ...selectCreateDialogProps,
    baseResModel: t.string(),
    baseResId: t.number(),
    // the kinds of media that can be imported
    allowedMediaTypes: t.array(t.selection(MEDIA_TYPES)).optional(),
    // the video files can be imported by url, with the videos
    allowVideoFile: t.boolean().optional(),
    // list the results of the external sources (media library, Unsplash...)
    // when a text is searched
    useMediaLibrary: t.boolean().optional(),
    // called with each uploaded attachment (e.g. to attach it to a message)
    onAttachmentChange: t.function().optional(),
    // the xmlid of the tag set on the imported links
    urlMediaTag: t.string().optional(),
};

export class MediaManagerDialog extends SelectCreateDialog {
    static template = "html_editor.MediaManagerDialog";
    props = useProps(mediaManagerDialogProps);

    setup() {
        super.setup();
        // the data of the selected records, given to `onSelected`
        this.records = [];

        const { onSelectionChanged } = this.baseViewProps;
        this.onSelectionChanged = (resIds, records) => {
            onSelectionChanged(resIds);
            this.records = records;
            if (resIds.length && !this.props.multiSelect) {
                this.select(resIds);
            }
        };

        // the chosen media of the external sources, saved as attachments when
        // the selection is confirmed
        this.externalMedia = [];
        this.externalQuery = "";
        this.state.externalMediaCount = 0;
        this.onExternalSelectionChanged = (media, query) => {
            this.externalMedia = media;
            this.externalQuery = query;
            this.state.externalMediaCount = media.length;
            if (media.length && !this.props.multiSelect) {
                this.select([]);
            }
        };

        // the only expected media was just imported: it is chosen (defined
        // once, the view is loaded again when its props change)
        this.onSingleMediaImported = (attachment) => {
            this.records = [this.getAttachmentData(attachment)];
            return this.select([attachment.id]);
        };
    }

    /**
     * @param {Object} attachment its data given by the server (see
     *      `_get_media_info`)
     * @returns {Object} as the data of the records of the kanban view
     */
    getAttachmentData(attachment) {
        return {
            ...attachment,
            local_url: attachment.image_src || attachment.url,
            display_name: attachment.description || attachment.name,
        };
    }

    get viewProps() {
        const props = {
            ...omit(super.viewProps, "forceGlobalClick", "display", "onSelectionChanged"),
            type: "kanban",
            allowSelectors: true,
            baseResModel: this.props.baseResModel,
            baseResId: this.props.baseResId,
            allowedMediaTypes: this.props.allowedMediaTypes ?? [IMAGE_TYPE],
            allowVideoFile: !!this.props.allowVideoFile,
            onSelectionChanged: this.onSelectionChanged,
            useMediaLibrary: !!this.props.useMediaLibrary,
            onExternalSelectionChanged: this.onExternalSelectionChanged,
            onAttachmentChange: this.props.onAttachmentChange,
            urlMediaTag: this.props.urlMediaTag,
            ...(!this.props.multiSelect && {
                onSingleMediaImported: this.onSingleMediaImported,
            }),
        };
        return props;
    }

    async select(resIds) {
        if (!this.props.onSelected) {
            return;
        }
        return this.executeOnceAndClose(async () => {
            const records = this.records.filter((rec) => resIds.includes(rec.id));
            // the external media become attachments, given as the records of
            // the kanban view
            const attachments = await saveExternalMedia(this.externalMedia, {
                query: this.externalQuery,
                resModel: this.props.baseResModel,
                // none when the edited record is not saved yet
                resId: this.props.baseResId > 0 ? this.props.baseResId : false,
                env: this.env,
            });
            records.push(...attachments.map(this.getAttachmentData));
            await this.props.onSelected(
                records.map((record) => record.id),
                records
            );
        });
    }
}

/**
 * The id of the edited record, -1 when there is none: the html fields give
 * `false` for a new record, the website builder gives the `data-oe-id`
 * attribute (a string).
 *
 * @param {number|string|false} [resId]
 * @returns {number}
 */
export function getBaseResId(resId) {
    return parseInt(resId) || -1;
}

export function getMediaManagerDialogProps(recordInfo) {
    return {
        title: _t("Select a media"),
        resModel: "ir.attachment",
        // as the upload routes: without a record, the media are public
        baseResModel: recordInfo.resModel ?? "ir.ui.view",
        baseResId: getBaseResId(recordInfo.resId),
        noCreate: true,
        domain: getRecordDomain(recordInfo.resModel, getBaseResId(recordInfo.resId)),
        context: {
            kanban_view_ref: "html_editor.mediamanager_media_kanban",
            search_view_ref: "html_editor.mediamanager_media_search",
        },
    };
}
