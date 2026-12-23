import { _t } from "@web/core/l10n/translation";
import { markup, Plugin, usePlugin } from "@odoo/owl";
import { ORM } from "@web/core/orm_plugin";
import { registry } from "@web/core/registry";
import { services } from "@web/core/services";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

export class AccountMovePlugin extends Plugin {
    action = usePlugin(ActionPlugin);
    orm = usePlugin(ORM);

    async getDeletionDialogBody(body, moveIds) {
        const isMoveEndOfChain = await this.orm.call("account.move", "check_move_sequence_chain", [moveIds]);
        if (!isMoveEndOfChain) {
            const message = _t("This operation will create a gap in the sequence.");
            return markup`<div class="alert alert-warning mt-2">${message}</div>${body}`;
        }
        return body;
    }

    async downloadPdf(accountMoveId, target = "download") {
        const downloadAction = await this.orm.call(
            "account.move",
            "action_invoice_download_pdf",
            [accountMoveId, target]
        );
        await this.action.doAction(downloadAction);
    }
}

services.add(AccountMovePlugin);

/**
 * -----------------------------------------------------------------------------
 * @todo owl3 migration
 * temporary - to remove when all use of the account_move service are removed
 * -----------------------------------------------------------------------------
 */
export const accountMoveService = {
    dependencies: ["action", "dialog", "orm"],
    start() {
        return usePlugin(AccountMovePlugin);
    },
};

registry.category("services").add("account_move", accountMoveService);
