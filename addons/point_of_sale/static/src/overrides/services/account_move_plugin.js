import { AccountMovePlugin } from "@account/services/account_move_plugin";
import { isIosApp, isIOS } from "@web/core/browser/feature_detection";
import { patch } from "@web/core/utils/patch";

patch(AccountMovePlugin.prototype, {
    async downloadPdf(accountMoveId, target = "download") {
        if (isIosApp() || isIOS()) {
            return super.downloadPdf(accountMoveId, "_blank");
        }
        super.downloadPdf(accountMoveId, target);
    },
});
