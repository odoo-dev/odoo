import { usePlugin } from "@odoo/owl";
import { ListController } from "@web/views/list/list_controller";
import { useService } from "@web/core/utils/hooks";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";


export class DataCleaningCommonListController extends ListController {

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notificationService = usePlugin(NotificationPlugin);
    }
};
