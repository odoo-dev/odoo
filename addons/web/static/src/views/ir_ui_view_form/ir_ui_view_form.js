import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { rpcBus } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { HistoryDialog } from "@web/views/history_dialog/history_dialog";

class IrUiViewFormController extends FormController {
    getStaticActionMenuItems() {
        return {
            ...super.getStaticActionMenuItems(),
            versionHistory: {
                isAvailable: () => !this.model.root.isNew,
                sequence: 15,
                icon: "history",
                description: _t("Version History"),
                callback: () => this.openHistoryDialog(),
            },
        };
    }

    async openHistoryDialog() {
        const record = this.model.root;
        const { resId, resModel, context } = record;
        const revisions = await this.orm.call(resModel, "get_arch_history", [[resId]], { context });
        this.dialogService.add(HistoryDialog, {
            title: _t("View Version History"),
            revisions,
            enableSplit: true,
            loadRevision: (revisionId) =>
                this.orm.call(resModel, "get_arch_revision", [[resId], revisionId], { context }),
            restoreRequested:
                this.canEdit && !this.props.readonly
                    ? (revisionId, content, close) =>
                          this.confirmRestore(record, revisionId, content, close)
                    : undefined,
        });
    }

    confirmRestore(record, revisionId, content, close) {
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Restore this version?"),
            body: _t("This will replace the current view architecture with the selected version."),
            confirmLabel: _t("Restore"),
            confirm: async () => {
                await this.orm.call(
                    record.resModel,
                    "restore_arch_revision",
                    [[record.resId], revisionId, content],
                    {
                        context: record.context,
                    }
                );
                rpcBus.trigger("CLEAR-CACHES", "get_views");
                await record.load();
                close();
            },
        });
    }
}

registry
    .category("views")
    .add("ir_ui_view_form", { ...formView, Controller: IrUiViewFormController });
