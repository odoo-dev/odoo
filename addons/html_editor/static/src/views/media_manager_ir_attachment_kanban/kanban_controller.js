import { KanbanController, kanbanControllerProps } from "@web/views/kanban/kanban_controller";
import { t, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { AttachmentError } from "@html_editor/main/media/media_dialog/file_selector";
import { MEDIA_TYPES } from "@html_editor/main/media/media_manager/helpers";

export const MediaManagerKanbanControllerProps = {
    ...kanbanControllerProps,
    baseResModel: t.string(),
    baseResId: t.number().optional(),
    allowedMediaTypes: t.array(t.selection(MEDIA_TYPES)).optional(),
    allowVideoFile: t.boolean().optional(),
    useMediaLibrary: t.boolean().optional(),
    onExternalSelectionChanged: t.function().optional(),
    onAttachmentChange: t.function().optional(),
    urlMediaTag: t.string().optional(),
    onSingleMediaImported: t.function().optional(),
};
export class MediaManagerKanbanController extends KanbanController {
    static template = "html_editor.MediaManagerKanbanView";
    props = useProps(MediaManagerKanbanControllerProps);

    /**
     * @override
     * The media used in a view are not deleted: the views are listed instead.
     */
    deleteRecord(record) {
        const confirm = async () => {
            const { [record.resId]: views } = await rpc("/html_editor/attachment/remove", {
                ids: [record.resId],
            });
            if (views) {
                this.model.dialog.add(AttachmentError, { views });
            } else {
                await this.model.root.load();
            }
        };
        this.deleteRecordsWithConfirmation({ confirm }, [record]);
    }

    async onSelectionChanged() {
        if (this.props.onSelectionChanged) {
            const resIds = await this.model.root.getResIds(true);
            const records = this.model.root.records
                .filter((record) => resIds.includes(record.data.id))
                .map((rec) => rec.data);
            this.props.onSelectionChanged(resIds, records);
        }
    }
}
