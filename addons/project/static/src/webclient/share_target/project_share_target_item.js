import { ShareTargetItem } from "@web/webclient/share_target/share_target_item";
import { registry } from "@web/core/registry";
import { computed, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class ProjectShareTargetItem extends ShareTargetItem {
    static name = _t("Task");
    static sequence = 5;
    static template = "project.ShareTargetItem";

    projectsDomain = [["is_template", "=", false]];
    projects = signal([]);
    selectedProject = signal(false);
    hasMultiProjects = computed(() => this.projects().length > 1);

    projectRecordProps = computed(() => ({
        mode: "readonly",
        values: { project: this.selectedProject() },
        fieldNames: ["project"],
        fields: {
            project: {
                name: "project",
                type: "many2one",
                relation: "project.project",
                domain: this.projectsDomain,
            },
        },
        hooks: {
            onRecordChanged: (record) => {
                this.selectedProject.set(record.data.project);
            },
        },
    }));

    async update() {
        const { records } = await this.keepLast.add(
            this.orm.webSearchRead("project.project", this.projectsDomain, {
                specification: { id: {}, display_name: {} },
                context: this.context(),
            })
        );
        this.projects.set(records);
        this.selectedProject.set(records[0] || false);
    }

    modelName() {
        return "project.task";
    }

    context() {
        return {
            ...super.context(),
            default_project_id: this.selectedProject().id ?? false,
        };
    }
}

registry.category("share_target_items").add("project", ProjectShareTargetItem);
