import { KanbanController } from "@web/views/kanban/kanban_controller";

/** Controller of the channel kanbans that the messaging menu opens in a dialog. */
export class ChannelKanbanController extends KanbanController {
    /** @override */
    async openRecord(record, { newWindow } = {}) {
        if (this.props.info.mode !== "inDialog") {
            return super.openRecord(...arguments);
        }
        // An action opened in a dialog cannot switch view: open the form as a new action instead.
        return this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                res_model: record.resModel,
                res_id: record.resId,
                views: [[false, "form"]],
                target: "current",
            },
            { newWindow }
        );
    }
}
