import { MultiSelectionButtons } from "@web/views/view_components/multi_selection_buttons";
import { useService } from "@web/core/utils/hooks";

export class EventSlotCalendarMultiSelectionButtons extends MultiSelectionButtons {
    // Add a hint to ensure users understand they need to select days or a time range to add slots.
    static template = "event.EventSlotCalendarMultiSelectionButtons";

    setup() {
        super.setup();
        this.uiService = useService("ui");
    }
};
