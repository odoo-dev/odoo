import { KanbanRecord } from "@web/views/kanban/kanban_record";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_plugin";

import { IMAGE_MIMETYPES } from "@html_editor/main/media/media_manager/helpers";

export class MediaManagerKanbanRecord extends KanbanRecord {
    static template = "html_editor.MediaManagerKanbanRecord";

    setup() {
        super.setup();
        this.fileViewer = useFileViewer();
    }

    getCardClasses() {
        let classes = super.getCardClasses().split(" ");
        // the cards keep their size, whatever the number of cards
        classes = classes.filter((c) => !["flex-grow-1", "flex-md-shrink-1"].includes(c));
        classes.push("flex-grow-0");
        classes.push("flex-md-shrink-0");
        if (this.props.record.data.is_favorite) {
            classes.push("o_record_starred");
        }
        return classes.join(" ");
    }

    onGlobalClick(ev, _newWindow) {
        if (ev.target.closest(this.constructor.CANCEL_GLOBAL_CLICK)) {
            return;
        }

        if (!ev.target.closest(".o_record_interactive")) {
            this.toggleSelected();
        }
    }

    get isImage() {
        return IMAGE_MIMETYPES.includes(this.props.record.data.mimetype);
    }

    // actions

    previewImage() {
        const src = `/web/image/${this.props.record.data.id}`;
        const fileModel = {
            isImage: true,
            isViewable: true,
            name: this.props.record.data.display_name,
            defaultSource: src,
            downloadUrl: src,
        };
        this.fileViewer.open(fileModel);
    }

    toggleSelected() {
        this.rootRef().focus();
        const { record } = this.props;
        this.props.toggleSelection(record);
    }

    toggleStarred() {
        this.rootRef().focus();
        const { record } = this.props;
        // Card records save on update, so the favorite is stored right away.
        return record.update({ is_favorite: !record.data.is_favorite });
    }

    deleteItem() {
        const { deleteRecord, record } = this.props;
        deleteRecord(record);
    }
}
