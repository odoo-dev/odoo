import { Component, proxy, useProps } from "@odoo/owl";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

const SKIP_PUBLISH_DIALOG_KEY = "website_no_publish_website_draft_dialog";

/**
 * Asks the user to confirm a draft publish/delete, unless they opted out.
 * Deleting can't be undone, so it is always confirmed.
 *
 * @returns {Promise<boolean>} whether the action is confirmed
 */
export function confirmDraftAction(dialog, isPublishing) {
    if (isPublishing && localStorage.getItem(SKIP_PUBLISH_DIALOG_KEY)) {
        return Promise.resolve(true);
    }
    return new Promise((resolve) => {
        dialog.add(
            DraftActionDialog,
            { isPublishing, confirm: () => resolve(true) },
            { onClose: () => resolve(false) }
        );
    });
}

export class DraftActionDialog extends Component {
    static components = { CheckBox, Dialog };
    static template = "website_builder.DraftDialog";
    props = useProps({
        isPublishing: Boolean,
        confirm: Function,
        close: Function,
    });

    setup() {
        this.state = proxy({ shouldShowAgain: true });
        const { isPublishing } = this.props;
        this.title = isPublishing ? _t("Publish your draft?") : _t("Discard your draft?");
        if (isPublishing) {
            this.body = _t("Your visitors will see the draft of your whole website right away.");
            this.hint = _t("You can go back to the current website from the version history.");
        } else {
            this.body = _t("All the unpublished changes of your website will be lost.");
            this.hint = _t("This cannot be undone.");
        }
    }

    toggleShouldShowAgain() {
        this.state.shouldShowAgain = !this.state.shouldShowAgain;
    }

    onConfirmClick() {
        if (!this.state.shouldShowAgain) {
            localStorage.setItem(SKIP_PUBLISH_DIALOG_KEY, true);
        }
        this.props.confirm();
        this.props.close();
    }
}
