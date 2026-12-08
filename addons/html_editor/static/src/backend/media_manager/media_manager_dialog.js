import { _t } from "@web/core/l10n/translation";
import { omit } from "@web/core/utils/objects";
import { getRecordDomain } from "@html_editor/main/media/media_manager/domain_helper";
import { IMAGE_TYPE, MEDIA_TYPES } from "@html_editor/main/media/media_manager/helpers";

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
    // called with each uploaded attachment (e.g. to attach it to a message)
    onAttachmentChange: t.function().optional(),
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
    }

    get viewProps() {
        const props = {
            ...omit(super.viewProps, "forceGlobalClick", "display", "onSelectionChanged"),
            type: "kanban",
            allowSelectors: true,
            baseResModel: this.props.baseResModel,
            baseResId: this.props.baseResId,
            allowedMediaTypes: this.props.allowedMediaTypes ?? [IMAGE_TYPE],
            onSelectionChanged: this.onSelectionChanged,
            onAttachmentChange: this.props.onAttachmentChange,
        };
        return props;
    }

    async select(resIds) {
        const records = this.records.filter((rec) => resIds.includes(rec.id));
        if (this.props.onSelected) {
            this.executeOnceAndClose(() => this.props.onSelected(resIds, records));
        }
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
