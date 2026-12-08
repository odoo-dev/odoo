import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { useDomState } from "@html_builder/core/utils";
import { BuilderColorPicker } from "@html_builder/core/building_blocks/builder_colorpicker";
import { BuilderSelect } from "@html_builder/core/building_blocks/builder_select";
import { BuilderSelectItem } from "@html_builder/core/building_blocks/builder_select_item";
import { BuilderNumberInput } from "@html_builder/core/building_blocks/builder_number_input";
import { BuilderSlidingPanel } from "@html_builder/core/building_blocks/builder_sliding_panel";
import { HighlightThemeRowPlugin } from "@html_builder/sidebar/highlight_theme_row_plugin";
import { Plugin, shared } from "@html_editor/plugin";
import {
    BUTTON_SIZES,
    BUTTON_TYPES,
    DEFAULT_BUTTON_SHAPE,
    getButtonType,
} from "@html_editor/utils/button_style";
import { usePlugin } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { ButtonShapeAction, ButtonSizeAction, ButtonTypeAction } from "./button_class_actions";
import { ButtonShapeSelect } from "./button_shape_select";
import { CustomButtonLook } from "./custom_button_look";
import { CustomButtonPanel } from "./custom_button_panel";
import {
    ButtonFillColorAction,
    ButtonFontSizeAction,
    ButtonInlineStyleAction,
    ButtonPaddingAction,
    ButtonTextColorAction,
} from "./custom_style_actions";

/**
 * [PROP] The button style config, merged from the `button_style_config` resources:
 * - `saveUnit`: the unit the lengths of a Custom button are saved in;
 * - `defaultShape(el)`: the Style a button with no style class shows ("fill" |
 *   "outline"); picking it removes the class;
 * - `shapeReset`: whether the Style select has a × back to `defaultShape`,
 *   shown when the button has its own Style class;
 * - `CustomLook`: the CustomButtonLook class of a Custom button;
 * - `customOnlyStyles`: styles only a Custom button has, copied on the switch
 *   to Custom where its type sets them, always cleared when leaving it.
 */
export class ButtonStyleOptionPlugin extends Plugin {
    static id = "buttonStyleOption";
    static shared = shared(["getConfig", "getLook"]);
    resources = {
        builder_actions: {
            ButtonTypeAction,
            ButtonSizeAction,
            ButtonShapeAction,
            ButtonFillColorAction,
            ButtonInlineStyleAction,
            ButtonPaddingAction,
            ButtonFontSizeAction,
            ButtonTextColorAction,
        },
    };

    setup() {
        this.buttonConfig = Object.assign(
            {
                saveUnit: "px",
                defaultShape: () => DEFAULT_BUTTON_SHAPE,
                shapeReset: false,
                CustomLook: CustomButtonLook,
                customOnlyStyles: [],
            },
            ...this.getResource("button_style_config")
        );
    }

    getConfig() {
        return this.buttonConfig;
    }

    /** [PROP] The config's CustomLook of `el`. */
    getLook(el) {
        return new this.buttonConfig.CustomLook(el, this.buttonConfig);
    }
}

/**
 * [PROP] The button option: Type (its Custom brush opens CustomButtonPanel),
 * the Custom colors, Size and Style. Subclasses add rows.
 */
export class ButtonStyleOption extends BaseOptionComponent {
    static id = "button_style_option";
    static template = "html_builder.ButtonStyleOption";
    static dependencies = ["buttonStyleOption"];
    static components = {
        BuilderColorPicker,
        BuilderSelect,
        BuilderSelectItem,
        BuilderNumberInput,
        BuilderSlidingPanel,
        ButtonShapeSelect,
        CustomButtonPanel,
    };
    buttonSizesData = BUTTON_SIZES;
    buttonTypesData = BUTTON_TYPES;

    setup() {
        super.setup();
        this.highlightThemeRow = usePlugin(HighlightThemeRowPlugin);
        this.state = useDomState((el) => ({
            buttonCombinationClass: this.findColorCombination(el),
            currentButtonType: getButtonType(el),
        }));
        this.customPanelLabel = _t("Custom Style");
        const { defaultShape, shapeReset } = this.dependencies.buttonStyleOption.getConfig();
        this.defaultShape = defaultShape;
        this.shapeReset = shapeReset;
    }

    /** [PROP] The edit icon of a type: opens `getThemeTarget(buttonType)`. */
    getEditAction(buttonType) {
        const target = this.getThemeTarget(buttonType);
        if (!target || !this.highlightThemeRow.openThemeTab) {
            return;
        }
        return { onClick: () => this.highlightThemeRow.openThemeOption(target) };
    }

    /**
     * [PROP] Where the edit icon of `buttonType` leads in the Theme tab (the
     * `openThemeOption` argument), `null` for no edit icon. Here, the type's
     * row of the current color preset in Theme > Colors.
     *
     * @param {string} buttonType
     * @returns {{ presetId?: number, targetRowId: string } | null}
     */
    getThemeTarget(buttonType) {
        return {
            presetId: parseInt(this.state.buttonCombinationClass.replace("o_cc", "")),
            targetRowId: `btn-${buttonType}`,
        };
    }

    findColorCombination(el) {
        // Crawl the DOM upwards until a cc class is found, otherwise return cc1
        const ccClasses = ["o_cc1", "o_cc2", "o_cc3", "o_cc4", "o_cc5"];
        const ccSelector = ccClasses.map((cls) => `.${cls}`).join(",");
        const ccElement = el.closest(ccSelector);
        if (!ccElement) {
            return ccClasses[0];
        }
        const matchedClass = ccClasses.find((cls) => ccElement.classList?.contains(cls));
        return matchedClass;
    }
}

registry.category("builder-plugins").add(ButtonStyleOptionPlugin.id, ButtonStyleOptionPlugin);
registry.category("builder-options").add(ButtonStyleOption.id, ButtonStyleOption);
