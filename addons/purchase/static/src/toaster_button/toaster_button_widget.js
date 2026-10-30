import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, t, useProps, usePlugin } from "@odoo/owl";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";

class ButtonWithNotification extends Component {
    static template = "purchase.ButtonWithNotification";
    props = useProps({
        ...standardWidgetProps,
        additionalClasses: t.string(),
        method: t.string(),
        title: t.string(),
    });
    setup() {
        this.orm = useService("orm");
        this.notification = usePlugin(NotificationPlugin);
    }

    async onClick() {
        const result = await this.orm.call(this.props.record.resModel, this.props.method, [
            this.props.record.resId,
        ]);
        if (result) {
            const message = result.toast_message;
            this.notification.add(message, { type: result?.toast_type || "success" });
        }
    }
}

export const buttonWithNotification = {
    component: ButtonWithNotification,
    extractProps: ({ attrs }) => ({
        additionalClasses: attrs.additionalClasses,
        method: attrs.button_name,
        title: attrs.title,
    }),
};
registry.category("view_widgets").add("toaster_button", buttonWithNotification);
