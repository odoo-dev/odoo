import { generateMissingAttachmentThumbnails } from "@mail/core/common/attachment_thumbnail";
import { UploadButton } from '@product/js/product_document_kanban/upload_button/upload_button';
import { KanbanController } from '@web/views/kanban/kanban_controller';

export class ProductDocumentKanbanController extends KanbanController {
    static components = { ...KanbanController.components, UploadButton };

    setup() {
        super.setup();
        this.uploadRoute = '/product/document/upload';
        this.formData = {
            'res_model': this.props.context.default_res_model,
            'res_id': this.props.context.default_res_id,
            'hideUploadButton': !!this.props.context.hide_upload_button,
        };
    }

    get modelParams() {
        const params = super.modelParams;
        if (this.props.archInfo.activeActions.edit) {
            // generate the missing thumbnails after each load (search, pager, upload...)
            const { onRootLoaded } = params.hooks;
            params.hooks.onRootLoaded = (root) => {
                // not awaited: the model awaits this hook before displaying the records
                generateMissingAttachmentThumbnails(
                    root.records.map(({ data }) => ({
                        id: data.ir_attachment_id.id,
                        mimetype: data.mimetype,
                        has_thumbnail: data.has_thumbnail,
                    }))
                );
                return onRootLoaded?.(root);
            };
        }
        return params;
    }
}
