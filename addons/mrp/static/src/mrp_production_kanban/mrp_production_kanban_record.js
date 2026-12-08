import { KanbanRecord } from "@web/views/kanban/kanban_record";

export class MrpProductionKanbanRecord extends KanbanRecord {
    getCardClasses(...args) {
        return super.getCardClasses(args) + (this.record.is_delayed.raw_value ? ' bg-danger-subtle' : '');
    }
}
