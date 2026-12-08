import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BorderConfigurator } from "@html_builder/plugins/border_configurator_option";
import { ButtonSelectRow } from "./button_select_row";
import { ButtonSizedRow } from "./button_sized_row";
import { BUTTON_ROW_INPUTS, DEFAULT_FONT_WEIGHTS, TEXT_STYLE_ITEMS } from "./utils";

/**
 * [PROP] The rows of the Custom Style panel: they write the button's inline
 * style. ButtonStyleOption shows it in its Custom brush; a subclass of the
 * option may swap in a subclass of the panel that adds rows.
 */
export class CustomButtonPanel extends BaseOptionComponent {
    static template = "html_builder.CustomButtonPanel";
    static dependencies = ["buttonStyleOption"];
    static components = { BorderConfigurator, ButtonSelectRow, ButtonSizedRow };
    inputs = BUTTON_ROW_INPUTS;
    textStyleItems = TEXT_STYLE_ITEMS;
    fontWeightItems = DEFAULT_FONT_WEIGHTS;

    setup() {
        super.setup();
        this.saveUnit = this.dependencies.buttonStyleOption.getConfig().saveUnit;
    }
}
