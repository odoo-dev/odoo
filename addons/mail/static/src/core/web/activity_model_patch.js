import { Activity } from "@mail/core/common/activity_model";
import { formatDate, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";

import { isEmptyBlock } from "@html_editor/utils/dom_info";

import { createElementWithContent } from "@web/core/utils/html";
import { patch } from "@web/core/utils/patch";

patch(Activity.prototype, {
    setup() {
        super.setup(...arguments);
        this.isNoteEmpty = this.computed(
            () => !this.note || isEmptyBlock(createElementWithContent("div", this.note))
        );
    },
    get dateDeadlineFormatted() {
        return formatDate(this.date_deadline);
    },
    get dateDoneFormatted() {
        return formatDate(this.date_done);
    },
    get dateCreateFormatted() {
        return formatDateTime(this.create_date);
    },
    async edit() {
        await new Promise((resolve) =>
            this.store.action.doAction(
                {
                    type: "ir.actions.act_window",
                    name: _t("Schedule Activity"),
                    res_model: "mail.activity",
                    view_mode: "form",
                    views: [[false, "form"]],
                    target: "new",
                    res_id: this.id,
                    context: {
                        default_res_model: this.res_model,
                        default_res_id: this.res_id,
                        dialog_size: "medium",
                    },
                },
                {
                    onClose: resolve,
                }
            )
        );
    },
    /** @param {number[]} attachmentIds */
    async markAsDone(attachmentIds = []) {
        await this.store.orm.call("mail.activity", "action_feedback", [[this.id]], {
            attachment_ids: attachmentIds,
            feedback: this.feedback,
        });
    },
    /** @returns {Promise<import("@web/webclient/actions/action_plugin").ActionDescription>} */
    async markAsDoneAndScheduleNext() {
        return this.store.orm.call("mail.activity", "action_feedback_schedule_next", [[this.id]], {
            feedback: this.feedback,
        });
    },
    remove({ broadcast = true } = {}) {
        if (!this.exists()) {
            return;
        }
        this.delete();
        if (broadcast) {
            this.store.activityBroadcastChannel?.postMessage({
                type: "DELETE",
                payload: { id: this.id },
            });
        }
    },
});
