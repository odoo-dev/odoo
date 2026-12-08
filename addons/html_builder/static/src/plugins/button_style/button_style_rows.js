import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BuilderNumberInput } from "@html_builder/core/building_blocks/builder_number_input";
import { StyleAction, withoutTransition } from "@html_builder/core/core_builder_action_plugin";
import { parseRfs, rfs } from "@html_builder/utils/utils_css";
import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/** [PROP] Sets the inline `style` of `el` with no `.btn` transition. */
export function setStyleWithoutTransition(el, style, value) {
    withoutTransition(el, () => el.style.setProperty(style, value));
}

/**
 * [PROP] A number input that, once emptied, writes nothing and shows the
 * previous value again, whatever its action (inline style, theme variable).
 */
export class ButtonStyleNumberInput extends BuilderNumberInput {
    setup() {
        super.setup();
        const { commit, preview } = this;
        this.preview = (value) => (value.trim() ? preview(value) : this.revertPreview());
        this.commit = (value) => {
            if (value.trim()) {
                return commit(value);
            }
            this.revertPreview();
            return this.displayValue;
        };
    }

    /**
     * [PROP] Cancels the preview of what was typed before emptying, then
     * reads the value again, since no DOM change would trigger it.
     */
    revertPreview() {
        if (!this.env.editor.isDestroyed) {
            this.env.editor.shared.operation.next(() => this.env.triggerDomUpdated());
        }
    }
}

/**
 * [PROP] The rows of a button style panel, in order, by id. A row with
 * `inputs` is an html_builder.ButtonSizedRow (an input per size).
 */
export const DEFAULT_ROWS = [
    { id: "textStyle" },
    { id: "fontFamily" },
    { id: "fontSize", label: _t("Font Size"), inputs: [{ prop: "font-size" }] },
    { id: "fontWeight" },
    { id: "roundCorners", label: _t("Round Corners"), inputs: [{ prop: "border-radius" }] },
    { id: "border" },
    {
        id: "padding",
        label: _t("Padding"),
        inputs: [
            { prop: "padding-y", tooltip: _t("Vertical padding"), icon: "height", min: 0 },
            { prop: "padding-x", tooltip: _t("Horizontal padding"), icon: "arrow_range", min: 0 },
        ],
    },
];

/**
 * [PROP] The rows of a button style panel: Text Style, Font Family, Font
 * Size, Font Weight, Round Corners, Border, Padding. Other modules add or
 * replace rows through the `button_style_rows` resources, for the panels that
 * have one of their `scopes`:
 * - `{ id, after, scopes, ... }` is inserted after the row `after`;
 * - `{ id, scopes, ... }` with no `after` replaces the row `id`.
 * A row is rendered by its `Component` (props: `rows`, this component, and
 * `row`), or is an html_builder.ButtonSizedRow when it has `inputs`.
 */
export class ButtonStyleRows extends BaseOptionComponent {
    static template = "html_builder.ButtonStyleRows";
    static components = { ButtonStyleNumberInput };
    static propShape = {
        action: t.string().optional("buttonInlineStyle"),
        paramPrefix: t.string().optional(""),
        saveUnit: t.selection(["px", "rem"]).optional("px"),
        // [PROP] { id, label }[]: one collapsed sub-row per size (Font
        // Size, Round Corners, Padding).
        sizes: t.array().optional(() => []),
        // [PROP] The panel's scopes, for the `button_style_rows` resources:
        // "custom" for a Custom button's panel; none gets the default rows only.
        scopes: t.array().optional(() => []),
    };
    props = useProps(this.constructor.propShape);

    setup() {
        super.setup();
        // [PROP] The font picker needs builderFont, which mass_mailing
        // removes.
        const hasFontPicker = !!this.env.editor.shared.builderFont;
        this.rows = DEFAULT_ROWS.filter(({ id }) => hasFontPicker || id !== "fontFamily");
        for (const row of this.getResource("button_style_rows")) {
            const index = this.rows.findIndex(({ id }) => id === (row.after || row.id));
            const inScope = row.scopes.some((scope) => this.props.scopes.includes(scope));
            if (inScope && index !== -1) {
                this.rows.splice(row.after ? index + 1 : index, row.after ? 0 : 1, row);
            }
        }
    }

    param(prop, size) {
        return `${this.props.paramPrefix}${prop}${size ? `-${size}` : ""}`;
    }
}

/**
 * [PROP] The properties each padding or margin axis of the panel sets.
 */
export const AXIS_LONGHANDS = {
    "padding-y": ["padding-top", "padding-bottom"],
    "padding-x": ["padding-left", "padding-right"],
    "margin-y": ["--btn-margin-y"],
    "margin-x": ["--btn-margin-x"],
};

/**
 * [PROP] Sets a button's inline style. `padding-x|y` are set on both sides of their
 * axis, `margin-x|y` on the `--btn-margin-x|y` variable (website's CSS applies
 * it between buttons only). With a `themeFontSize` in the button style config, a
 * font size is written through `rfs()`, and read back as the value it was made
 * from. With `inlineOnly`, only the inline value is read ("" when unset).
 */
export class ButtonInlineStyleAction extends StyleAction {
    static id = "buttonInlineStyle";
    static dependencies = [...StyleAction.dependencies, "buttonStyleOption"];

    isResponsive(params) {
        return (
            params.mainParam === "font-size" &&
            !!this.dependencies.buttonStyleOption.getConfig().themeFontSize
        );
    }

    getSides(prop) {
        return AXIS_LONGHANDS[prop];
    }
    getValue({ editingElement, params }) {
        if (params.inlineOnly) {
            // [PROP] No inline value gives "" (the "Auto" item), not the
            // computed value.
            return editingElement.style.getPropertyValue(params.mainParam);
        }
        if (this.isResponsive(params)) {
            // [PROP] An inline font size that isn't a `min()` (old
            // content, code view) shows as computed.
            const inlineValue = editingElement.style.getPropertyValue(params.mainParam);
            const value = parseRfs(inlineValue);
            if (value) {
                return value;
            }
            // [PROP] With no inline value, show the theme value: the
            // computed size shrinks with the viewport (the mobile view).
            const themeValue =
                !inlineValue &&
                this.dependencies.buttonStyleOption.getConfig().themeFontSize(editingElement);
            if (themeValue) {
                return themeValue;
            }
        }
        const sides = this.getSides(params.mainParam);
        if (!sides) {
            return super.getValue(...arguments);
        }
        return withoutTransition(editingElement, () =>
            getComputedStyle(editingElement).getPropertyValue(sides[0])
        );
    }
    isApplied({ editingElement, params, value }) {
        if (params.inlineOnly) {
            return this.getValue({ editingElement, params }) === value;
        }
        return super.isApplied(...arguments);
    }
    apply({ editingElement, params, value }) {
        const responsiveValue = this.isResponsive(params) && value && rfs(value);
        if (responsiveValue && responsiveValue !== value) {
            // [PROP] Not `setStyle`: it splits a value on its spaces.
            setStyleWithoutTransition(editingElement, params.mainParam, responsiveValue);
            return;
        }
        const sides = this.getSides(params.mainParam);
        if (!sides) {
            return super.apply(...arguments);
        }
        for (const side of sides) {
            editingElement.style.setProperty(side, value);
        }
    }
}
