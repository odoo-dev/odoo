import { registry } from "@web/core/registry";
import { ShareTargetItem } from "@web/webclient/share_target/share_target_item";
import { computed, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class CrmShareTargetItem extends ShareTargetItem {
    static template = "crm.ShareTargetItem";
    static name = _t("Lead");
    static sequence = 4;

    teams = signal([]);
    selectedTeam = signal(false);
    teamsDomain = computed(() => [["company_id", "in", [this.currentCompany().id, false]]]);
    hasMultiTeams = computed(() => this.teams().length > 1);

    teamRecordProps = computed(() => ({
        mode: "readonly",
        values: { team: this.selectedTeam() },
        fieldNames: ["team"],
        fields: {
            team: {
                name: "team",
                type: "many2one",
                relation: "crm.team",
                domain: this.teamsDomain(),
            },
        },
        hooks: {
            onRecordChanged: (record) => {
                this.selectedTeam.set(record.data.team);
            },
        },
    }));

    async update() {
        const { records } = await this.keepLast.add(
            this.orm.webSearchRead("crm.team", this.teamsDomain(), {
                specification: { id: {}, display_name: {} },
                context: this.context(),
            })
        );
        this.teams.set(records);
        this.selectedTeam.set(records[0] || false);
    }

    modelName() {
        return "crm.lead";
    }

    context() {
        return {
            ...super.context(),
            default_team_id: this.selectedTeam().id,
        };
    }
}

registry.category("share_target_items").add("crm", CrmShareTargetItem);
