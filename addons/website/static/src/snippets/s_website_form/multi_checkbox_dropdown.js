import { usePlugin } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { BootstrapInstance } from "@web/core/utils/bootstrap_plugin";
import { Interaction } from "@web/public/interaction";

/**
 * Checkbox list displayed as a dropdown: the checkboxes are listed in the
 * dropdown menu and the checked ones are shown as pills, in selection order.
 */
export class MultiCheckboxDropdown extends Interaction {
    static selector = ".s_website_form_multiple[data-display='dropdown']";
    dynamicSelectors = {
        ...this.dynamicSelectors,
        _form: () => this.el.closest("form"),
    };
    dynamicContent = {
        ".s_website_form_input": { "t-on-change": this.onCheckboxChange },
        ".s_website_form_multiple_pill": {
            "t-att-class": (el) => ({ "d-none": !this.checkboxEls.get(el.dataset.value).checked }),
        },
        ".s_website_form_multiple_pill_remove": { "t-on-click.stop": this.onPillRemoveClick },
        ".s_website_form_multiple_placeholder": {
            "t-att-class": () => ({ "d-none": this.hasSelection() }),
        },
        ".s_website_form_multiple_remove_all": {
            "t-on-click.stop": this.onRemoveAllClick,
            "t-att-class": () => ({ "d-none": !this.hasSelection() }),
        },
        ".s_website_form_multiple_toggle_all": {
            "t-on-click": () => this.setAll(!this.areAllSelected()),
            "t-out": () => (this.areAllSelected() ? _t("Deselect all") : _t("Select all")),
        },
        _form: { "t-on-reset": this.restoreInitialSelection },
    };

    setup() {
        this.bootstrap = usePlugin(BootstrapInstance);
        this.toggleEl = this.el.querySelector("[data-bs-toggle='dropdown']");
        this.checkboxEls = new Map(
            [...this.el.querySelectorAll(".s_website_form_input")].map((el) => [el.value, el])
        );
        this.pillEls = new Map(
            [...this.el.querySelectorAll(".s_website_form_multiple_pill")].map((el) => [
                el.dataset.value,
                el,
            ])
        );
        this.registerCleanup(() => {
            this.bootstrap.getInstance(Dropdown, this.toggleEl)?.hide();
            this.restoreInitialSelection();
        });
    }

    /**
     * Restores the saved selection and puts the pills back in their rendered
     * order, so that no reordered DOM is left behind (e.g. saved by the
     * editor).
     */
    restoreInitialSelection() {
        for (const checkboxEl of this.checkboxEls.values()) {
            checkboxEl.checked = checkboxEl.defaultChecked;
            this.movePillLast(checkboxEl.value);
        }
    }

    /**
     * Moves the pill of the given checkbox after the other pills, so that the
     * pills are displayed in selection order.
     *
     * @param {string} value checkbox value
     */
    movePillLast(value) {
        // Moving the node (not CSS `order`) keeps the tab order = visual order.
        this.el
            .querySelector(".s_website_form_multiple_remove_all")
            .before(this.pillEls.get(value));
    }

    /**
     * @returns {boolean} whether at least one checkbox is checked
     */
    hasSelection() {
        return !!this.el.querySelector(".s_website_form_input:checked");
    }

    /**
     * @returns {boolean} whether every checkbox is checked
     */
    areAllSelected() {
        return !this.el.querySelector(".s_website_form_input:not(:checked)");
    }

    /**
     * Checking a checkbox programmatically does not trigger any event: notify
     * the form of the change (e.g. for the visibility conditions).
     */
    notifyChange() {
        this.el.dispatchEvent(new Event("input", { bubbles: true }));
    }

    /**
     * @param {boolean} checked
     */
    setAll(checked) {
        for (const checkboxEl of this.checkboxEls.values()) {
            if (checked && !checkboxEl.checked) {
                this.movePillLast(checkboxEl.value);
            }
            checkboxEl.checked = checked;
        }
        this.notifyChange();
    }

    /**
     * @param {Event} ev
     */
    onCheckboxChange(ev) {
        if (ev.currentTarget.checked) {
            this.movePillLast(ev.currentTarget.value);
        }
    }

    /**
     * @param {MouseEvent} ev
     */
    onPillRemoveClick(ev) {
        const { value } = ev.currentTarget.closest(".s_website_form_multiple_pill").dataset;
        this.checkboxEls.get(value).checked = false;
        this.notifyChange();
        // The clicked button gets hidden: keep the focus in the field.
        this.toggleEl.focus();
    }

    onRemoveAllClick() {
        this.setAll(false);
        // The clicked button gets hidden: keep the focus in the field.
        this.toggleEl.focus();
    }
}

registry
    .category("public.interactions")
    .add("website.form.multi_checkbox_dropdown", MultiCheckboxDropdown);
