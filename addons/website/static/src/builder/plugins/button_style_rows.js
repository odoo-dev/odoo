import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { _t } from "@web/core/l10n/translation";
import { FontWeightPicker } from "./theme/theme_font_weight_option";

/** [PROP] The Margin row, an html_builder.ButtonSizedRow after the other rows. */
export const MARGIN_ROW = {
    id: "margin",
    label: _t("Margin"),
    inputs: [
        { prop: "margin-y", tooltip: _t("Vertical margin"), icon: "height", min: 0 },
        { prop: "margin-x", tooltip: _t("Horizontal margin"), icon: "arrow_range", min: 0 },
    ],
};

// [PROP] The weights are read from the page's @font-face rules: a system
// font (Arial...) has none.
const FONT_WEIGHTS = [{ value: 400, label: _t("Normal") }];

/**
 * [PROP] Font Weight row of a Custom button: the weights of the button's font.
 */
export class ButtonFontWeightOption extends BaseOptionComponent {
    static template = "website.ButtonFontWeightOption";
    static components = { FontWeightPicker };
    static dependencies = ["themeTab"];

    setup() {
        super.setup();
        this.state = useDomState(async (el) => {
            const [fontName] = getComputedStyle(el).fontFamily.split(",");
            const weights = await this.dependencies.themeTab.getFontWeights(fontName.trim());
            return { weights: weights.length ? weights : FONT_WEIGHTS };
        });
    }
}
