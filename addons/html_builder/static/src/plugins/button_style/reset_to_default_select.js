import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/**
 * [PROP] A select (the default slot) and a × that resets the element to its
 * default value (e.g. the theme's), shown when the element's own value differs
 * from it. The slot gets `state`: `value` ("" when the element has none of its
 * own), `defaultValue`, `differs`.
 */
export class ResetToDefaultSelect extends BaseOptionComponent {
    static template = "html_builder.ResetToDefaultSelect";
    props = useProps({
        // (el) => the element's own value, "" when it has none.
        value: t.function(),
        // (el) => the default value.
        defaultValue: t.function(),
        // (state) => the action props of the ×.
        resetProps: t.function(),
        slots: t.object(),
    });

    setup() {
        super.setup();
        this.resetTitle = _t("Reset to default");
        this.state = useDomState((el) => {
            const value = this.props.value(el);
            const defaultValue = this.props.defaultValue(el);
            return { value, defaultValue, differs: !!value && value !== defaultValue };
        });
    }
}
