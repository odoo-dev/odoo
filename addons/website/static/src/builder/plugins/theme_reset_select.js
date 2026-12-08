import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/**
 * [PROP] A select (the default slot) and a × that resets the element to the
 * theme's value, shown when the element's own value differs from it. The slot
 * gets `state`: `value` ("" when the element follows the theme), `themeValue`,
 * `differs`.
 */
export class ThemeResetSelect extends BaseOptionComponent {
    static template = "website.ThemeResetSelect";
    props = useProps({
        // (el) => the element's own value, "" when it follows the theme.
        value: t.function(),
        // (el) => the theme's value.
        themeValue: t.function(),
        // (state) => the action props of the ×.
        resetProps: t.function(),
        slots: t.object(),
    });

    setup() {
        super.setup();
        this.resetTitle = _t("Reset to the theme's value");
        this.state = useDomState((el) => {
            const value = this.props.value(el);
            const themeValue = this.props.themeValue(el);
            return { value, themeValue, differs: !!value && value !== themeValue };
        });
    }
}
