import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { getThemeButtonValue } from "./customize_website_plugin";
import { ThemeResetSelect } from "./theme_reset_select";

export const BUTTON_EFFECTS = {
    hover: {
        label: _t("Hover Effect"),
        classPrefix: "o_btn_hover_",
        variable: "hover-effect",
        items: [
            { value: "none", label: _t("None") },
            { value: "darken", label: _t("Darken") },
            { value: "lighter", label: _t("Lighter") },
            { value: "lift", label: _t("Lift and Shadow") },
        ],
    },
    click: {
        label: _t("On Click Effect"),
        classPrefix: "o_btn_click_",
        variable: "click-effect",
        items: [
            { value: "none", label: _t("None") },
            { value: "ripple", label: _t("Ripple") },
        ],
    },
};

/**
 * [PROP] The Hover Effect and On Click Effect rows, for the theme's buttons or
 * links (`target`), or for one button. A button with no effect class follows
 * the theme's effect, shown as the select's label; the × removes a class that
 * differs from it.
 */
export class ButtonEffectRows extends BaseOptionComponent {
    static template = "website.ButtonEffectRows";
    static components = { ThemeResetSelect };
    props = useProps({
        scope: t.selection(["theme", "button"]),
        target: t.selection(["btn", "link"]).optional("btn"),
    });

    setup() {
        super.setup();
        this.effects = BUTTON_EFFECTS;
        this.kinds = Object.keys(BUTTON_EFFECTS);
        if (this.props.scope === "button") {
            this.resetRows = Object.fromEntries(
                this.kinds.map((kind) => [
                    kind,
                    {
                        value: (el) => this.getEffect(el, kind),
                        themeValue: () => this.getThemeEffect(kind),
                        resetProps: ({ value }) => ({
                            classAction: BUTTON_EFFECTS[kind].classPrefix + value,
                            inverseAction: true,
                        }),
                    },
                ])
            );
        }
    }

    getThemeEffect(kind) {
        return getThemeButtonValue(this.document, "", BUTTON_EFFECTS[kind].variable);
    }

    /**
     * [PROP] @param {HTMLElement} el the button
     * @param {"hover"|"click"} kind
     * @returns {string} the effect of the button's class, "" if none
     */
    getEffect(el, kind) {
        const { classPrefix, items } = BUTTON_EFFECTS[kind];
        return items.find(({ value }) => el.classList.contains(classPrefix + value))?.value || "";
    }

    /**
     * [PROP] The label of the applied effect: the button's, else the theme's.
     */
    getLabel(kind, { value, themeValue }) {
        const effect = value || themeValue;
        return BUTTON_EFFECTS[kind].items.find((item) => item.value === effect)?.label || effect;
    }
}
