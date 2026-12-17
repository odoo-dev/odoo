import { Plugin } from "@html_editor/plugin";
import { BuilderAction } from "@html_builder/core/builder_action";
import { registry } from "@web/core/registry";

// The mailing builder previews "mobile" below the md breakpoint (see
// `mobileBreakpoint` in mass_mailing_html_field.js), and the mail clients CSS
// switches layouts at the same width: use md responsive display classes.
const MOBILE_HIDDEN_CLASS = "o_snippet_mobile_invisible";
const DESKTOP_HIDDEN_CLASS = "o_snippet_desktop_invisible";
const OVERRIDE_INVISIBLE_CLASS = "o_snippet_override_invisible";

export class MassMailingToggleDeviceVisibilityAction extends BuilderAction {
    static id = "massMailingToggleDeviceVisibility";
    static dependencies = ["visibility", "history"];

    apply({ editingElement, params: { mainParam: visibility } }) {
        // Clean first as the buttons are not part of a group.
        this.clean({ editingElement });
        // The override is only set on an element hidden on the current device,
        // for which the button of that device toggles off through `clean`: if
        // it is set here, the element ends up visible on the current device.
        // Drop it so the element is not shown as hidden, and so its natural
        // display is read below.
        editingElement.classList.remove(OVERRIDE_INVISIBLE_CLASS);
        if (visibility === "no_desktop") {
            editingElement.classList.add("d-md-none", DESKTOP_HIDDEN_CLASS);
        } else if (visibility === "no_mobile") {
            const { display } = getComputedStyle(editingElement);
            editingElement.classList.add("d-none", `d-md-${display}`, MOBILE_HIDDEN_CLASS);
        }
        const isMobileView = this.config.isMobileView(editingElement);
        const show = visibility !== (isMobileView ? "no_mobile" : "no_desktop");
        this.dependencies.visibility.onOptionVisibilityUpdate(editingElement, show);
        this.dependencies.history.stageCustomOperation({
            revert: () => editingElement.classList.remove(OVERRIDE_INVISIBLE_CLASS),
        });
    }

    clean({ editingElement }) {
        editingElement.classList.remove(
            "d-none",
            "d-md-none",
            MOBILE_HIDDEN_CLASS,
            DESKTOP_HIDDEN_CLASS
        );
        const { display } = getComputedStyle(editingElement);
        editingElement.classList.remove(`d-md-${display}`);
        this.dependencies.history.stageCustomOperation({
            apply: () => editingElement.classList.remove(OVERRIDE_INVISIBLE_CLASS),
        });
    }

    isApplied({ editingElement, params: { mainParam: visibility } }) {
        return editingElement.classList.contains(
            visibility === "no_desktop" ? DESKTOP_HIDDEN_CLASS : MOBILE_HIDDEN_CLASS
        );
    }
}

export class DeviceVisibilityOptionPlugin extends Plugin {
    static id = "mass_mailing.DeviceVisibilityOption";
    resources = {
        builder_actions: { MassMailingToggleDeviceVisibilityAction },
        on_target_shown_handlers: this.onTargetShown.bind(this),
        on_target_hidden_handlers: this.onTargetHidden.bind(this),
    };

    /**
     * When an element hidden for the current preview device is shown from the
     * invisible elements panel, force its display so it can still be edited.
     *
     * @param {HTMLElement} editingEl
     */
    onTargetShown(editingEl) {
        const hiddenClass = this.config.isMobileView(editingEl)
            ? MOBILE_HIDDEN_CLASS
            : DESKTOP_HIDDEN_CLASS;
        if (editingEl.classList.contains(hiddenClass)) {
            editingEl.classList.add(OVERRIDE_INVISIBLE_CLASS);
        }
    }

    /**
     * @param {HTMLElement} editingEl
     */
    onTargetHidden(editingEl) {
        editingEl.classList.remove(OVERRIDE_INVISIBLE_CLASS);
    }
}

registry
    .category("mass_mailing-builder-plugins")
    .add(DeviceVisibilityOptionPlugin.id, DeviceVisibilityOptionPlugin);
