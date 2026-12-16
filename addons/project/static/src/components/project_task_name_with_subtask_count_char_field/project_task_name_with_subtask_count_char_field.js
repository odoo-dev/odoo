import { _t } from "@web/core/l10n/translation";
import { registry } from '@web/core/registry';
import { CharField, charField } from '@web/views/fields/char/char_field';
import { formatChar } from "@web/views/fields/formatters";

export class ProjectTaskNameWithSubtaskCountCharField extends CharField {
    static template = "project.ProjectTaskNameWithSubtaskCountCharField";
}

export function formatProjectTaskNameWithSubtaskCount(value, options = {}) {
    const formattedValue = formatChar(value, options);
    const { data } = options;
    if (!data?.subtask_count) {
        return formattedValue;
    }
    const subtaskCount = _t("%(closedCount)s/%(totalCount)s sub-tasks", {
        closedCount: data.closed_subtask_count,
        totalCount: data.subtask_count,
    });
    return `${formattedValue} (${subtaskCount})`;
}
formatProjectTaskNameWithSubtaskCount.extractOptions = formatChar.extractOptions;

export const projectTaskNameWithSubtaskCountCharField = {
    ...charField,
    component: ProjectTaskNameWithSubtaskCountCharField,
    fieldDependencies: [
        { name: "subtask_count", type: "integer" },
        { name: "closed_subtask_count", type: "integer" },
    ],
}
registry.category("fields").add("name_with_subtask_count", projectTaskNameWithSubtaskCountCharField);
registry.category("formatters").add("name_with_subtask_count", formatProjectTaskNameWithSubtaskCount);
