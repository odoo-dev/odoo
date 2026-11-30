import {
    Component,
    computed,
    onWillDestroy,
    onWillStart,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { generatePdfThumbnail } from "@web/core/utils/pdfjs";
import { registry } from "@web/core/registry";

export class ShareTargetDialog extends Component {
    static template = "web.ShareTargetDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
        files: t.array(t.instanceOf(File)),
        save: t.function(),
    });

    // toSorted is stable: the items of the same sequence keep their registration order
    shareTargetItems = registry
        .category("share_target_items")
        .getAll()
        .toSorted((itemA, itemB) => itemA.sequence - itemB.sequence);

    selectedItem = signal(this.shareTargetItems[0]);
    previewFile = computed(() => this.props.files[0]);
    previewFileUrl = signal(URL.createObjectURL(this.previewFile()));
    isSaving = signal(false);

    setup() {
        onWillStart(async () => {
            // generate preview if we use pdf
            if (this.previewFile().type.includes("pdf")) {
                await this._generatePdfPreview();
            }
        });
        onWillDestroy(() => URL.revokeObjectURL(this.previewFileUrl()));
    }

    async _generatePdfPreview() {
        const { thumbnail } = await generatePdfThumbnail(this.previewFileUrl(), {
            height: 768,
            width: 768,
        });
        URL.revokeObjectURL(this.previewFileUrl());
        this.previewFileUrl.set(`data:image/jpeg;base64,${thumbnail}`);
    }

    async save() {
        this.isSaving.set(true);
        await this.props.save();
        this.props.close();
    }
}
