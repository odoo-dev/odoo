import { Dialog } from "@web/core/dialog/dialog";
import { Component, proxy, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { QuantityButtons } from "@point_of_sale/app/components/buttons/quantity_buttons/quantity_buttons";
import { ProductInfoBanner } from "@point_of_sale/app/components/product_info_banner/product_info_banner";
import { ProductTemplateAttributeLine } from "@point_of_sale/app/models/product_template_attribute_line";
import { ProductTemplateAttributeValue } from "@point_of_sale/app/models/product_template_attribute_value";
import { ProductTemplate } from "@point_of_sale/app/models/product_template";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";

export const BaseProductAttributeProps = {
    attribute: t.instanceOf(ProductTemplateAttributeLine),
    selected: t.instanceOf(ProductTemplateAttributeValue),
    setSelected: t.function(),
    customValue: t.string(),
    setCustomValue: t.function(),
    allSelectedValues: t.array(t.instanceOf(ProductTemplateAttributeValue)),
    showExtraPrice: t.function(),
};

export class BaseProductAttribute extends Component {
    static template = "";

    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    }

    getFormatPriceExtra(val) {
        const sign = val < 0 ? "- " : "+ ";
        return sign + this.pos.formatCurrency(Math.abs(val));
    }
}

export class RadioProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.RadioProductAttribute";
    props = useProps(BaseProductAttributeProps);
}

export class PillsProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.PillsProductAttribute";
    props = useProps(BaseProductAttributeProps);
}

export class SelectProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.SelectProductAttribute";
    props = useProps(BaseProductAttributeProps);

    onChange(event) {
        this.props.setSelected(
            this.props.attribute.values().find((value) => value.id == event.target.value)
        );
    }
}

export class ColorProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.ColorProductAttribute";
    props = useProps(BaseProductAttributeProps);
}

export class ImageProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.ImageProductAttribute";
    props = useProps(BaseProductAttributeProps);
}

export class MultiProductAttribute extends BaseProductAttribute {
    static template = "point_of_sale.MultiProductAttribute";
    static components = { QuantityButtons };
    props = useProps({
        ...BaseProductAttributeProps,
        selected: t.array(t.instanceOf(ProductTemplateAttributeValue)).optional(),
        quantities: t.object().optional(),
        customValue: t.string().optional(),
    });

    setup() {
        super.setup(...arguments);
        this.state = proxy({
            quantities: this.props.attribute.values().reduce((acc, value) => {
                acc[value.id] =
                    this.props.quantities?.[value.id] ??
                    (this.props.selected?.includes(value) ? 1 : 0);
                return acc;
            }, {}),
        });
    }

    getMinSelectable(value) {
        return value.min_selectable ?? 0;
    }

    getMaxSelectable(value) {
        return value.max_selectable ?? 1;
    }

    getValueQty(value) {
        return this.state.quantities[value.id] || 0;
    }

    syncSelection() {
        const selected = this.props.attribute
            .values()
            .filter((val) => (this.state.quantities[val.id] || 0) > 0);
        this.props.setSelected(selected, { ...this.state.quantities });
    }

    onChange(value) {
        const minQty = this.getMinSelectable(value);
        const maxQty = this.getMaxSelectable(value);
        if (maxQty === 0) {
            return;
        }
        const currentQty = this.getValueQty(value);
        this.state.quantities[value.id] = currentQty === 0 ? Math.max(1, minQty) : minQty;
        this.syncSelection();
    }

    setValueQty(value, qty) {
        const minQty = this.getMinSelectable(value);
        const maxQty = this.getMaxSelectable(value);
        const nextQty = Math.max(minQty, Math.min(maxQty, Math.trunc(qty || 0)));
        this.state.quantities[value.id] = nextQty;
        this.syncSelection();
    }

    getExtraPriceLabel(value) {
        if (value.price_extra) {
            return this.getFormatPriceExtra(value.price_extra);
        }
        const qty = this.getValueQty(value);
        const freeQty = value.free_qty || 0;
        if (qty > freeQty) {
            return this.getFormatPriceExtra(value.getExtraPrice(qty));
        }
        const priceStr = this.getFormatPriceExtra(value.extra_price_after_free);
        return freeQty > 0
            ? _t("%(free)s free, %(price)s after", { free: freeQty, price: priceStr })
            : priceStr;
    }
}

export class ProductConfiguratorPopup extends Component {
    static template = "point_of_sale.ProductConfiguratorPopup";
    static components = {
        RadioProductAttribute,
        ProductInfoBanner,
        PillsProductAttribute,
        SelectProductAttribute,
        ColorProductAttribute,
        ImageProductAttribute,
        MultiProductAttribute,
        Dialog,
    };
    props = useProps({
        productTemplate: t.instanceOf(ProductTemplate),
        getPayload: t.function(),
        close: t.function(),
        hideAlwaysVariants: t.boolean().optional(),
        forceVariantValue: t.array().optional(),
        line: t.instanceOf(PosOrderline).optional(),
        comboItem: t.object().optional(),
    });

    setup() {
        this.pos = usePos();
        const attributes = this.attributes.reduce((acc, attribute) => {
            acc[attribute.id] = {
                selected: [],
                quantities: {},
                custom_value: "",
            };
            return acc;
        }, {});
        const lineAttributes = this.props.line?.selectedAttributes;
        if (lineAttributes) {
            for (const [attrLineId, attrData] of Object.entries(lineAttributes)) {
                attributes[attrLineId] = {
                    quantities: {},
                    ...attrData,
                };
            }
        }
        this.state = proxy({
            attributes,
        });

        if (!lineAttributes) {
            this.initAttributes();
        }
    }

    get attributes() {
        // Archived lines are loaded along with the archived variants still using them
        return this.props.productTemplate.attribute_line_ids.filter(
            (line) => line.active !== false
        );
    }

    get selectedValues() {
        return this.attributes
            .map((attrLine) => this.state.attributes[attrLine.id]?.selected || [])
            .flat();
    }

    get product() {
        let product = null;
        const hasVariants = this.attributes.some(
            (line) => line.attribute_id.create_variant !== "no_variant"
        );

        if (hasVariants) {
            const selectedAttributeValuesIds = this.selectedValues.map(({ id }) => id);
            product = this.props.productTemplate.product_variant_ids.find(
                (product) =>
                    product.product_template_variant_value_ids?.length > 0 &&
                    product.product_template_variant_value_ids.every(({ id }) =>
                        selectedAttributeValuesIds.includes(id)
                    )
            );
        }
        return product;
    }

    initAttributes() {
        const getNext = this.generateCombinations(this.attributes);

        let combination;
        while ((combination = getNext()) !== null) {
            if (!combination.some((value) => this.pos.doHaveConflictWith(value, combination))) {
                combination.forEach((value) => {
                    const forceVariant = this.props.forceVariantValue
                        ? Object.values(this.props.forceVariantValue).find(
                              (att) => att.attribute_line_id.id == value.attribute_line_id.id
                          )
                        : false;
                    this.state.attributes[value.attribute_line_id.id].selected =
                        forceVariant || value;
                });
                break;
            }
        }
        for (const attrLine of this.attributes) {
            if (attrLine.attribute_id.display_type !== "multi") {
                continue;
            }
            const attrState = this.state.attributes[attrLine.id];
            const selected = [];
            for (const value of attrLine.values()) {
                const minQty = value.min_selectable ?? 0;
                const maxQty = value.max_selectable ?? 1;
                const initialQty = Math.min(minQty, maxQty);
                if (initialQty > 0) {
                    attrState.quantities[value.id] = initialQty;
                    selected.push(value);
                }
            }
            attrState.selected = selected;
        }
    }

    generateCombinations(attributes) {
        const values = attributes
            .filter(({ attribute_id }) => attribute_id.display_type !== "multi")
            .map((attribute) => attribute.values());
        const indices = new Array(values.length).fill(0);
        let done = false;

        return function getNextCombination() {
            if (done) {
                return null;
            }
            const combination = indices.map((idx, i) => values[i][idx]);

            for (let i = values.length - 1; i >= 0; i--) {
                if (indices[i] < values[i].length - 1) {
                    indices[i]++;
                    break;
                } else {
                    indices[i] = 0;
                    if (i === 0) {
                        done = true;
                    }
                }
            }

            return combination;
        };
    }

    setSelected(attribute) {
        return (selected, quantities) => {
            if (!this.state.attributes[attribute.id]) {
                this.state.attributes[attribute.id] = {
                    selected: {},
                    quantities: {},
                    custom_value: "",
                };
            }
            this.state.attributes[attribute.id].selected = selected;
            if (quantities !== undefined) {
                this.state.attributes[attribute.id].quantities = quantities;
            }
        };
    }

    setCustomValue(attribute) {
        return (custom_value) => {
            if (!this.state.attributes[attribute.id]) {
                this.state.attributes[attribute.id] = {
                    selected: {},
                    custom_value: "",
                };
            }
            this.state.attributes[attribute.id].custom_value = custom_value;
        };
    }

    computePayload() {
        const attributeValueQuantities = {};
        for (const attrLine of this.attributes) {
            if (attrLine.attribute_id.display_type === "multi") {
                const attrState = this.state.attributes[attrLine.id];
                for (const val of attrState?.selected || []) {
                    const qty = attrState.quantities?.[val.id] ?? 1;
                    if (qty > 0) {
                        attributeValueQuantities[val.id] = qty;
                    }
                }
            }
        }
        return {
            attribute_value_ids: this.selectedValues.map((val) => val.id),
            attribute_custom_values: Object.values(this.state.attributes)
                .filter((attribute) => attribute.selected.is_custom)
                .reduce((acc, { selected, custom_value }) => {
                    acc[selected.id] = custom_value;
                    return acc;
                }, []),
            attribute_value_quantities: attributeValueQuantities,
            price_extra: this.priceExtra,
        };
    }

    isArchivedCombination() {
        const selectedValuesIds = this.selectedValues
            .filter((value) => value.attribute_id.create_variant === "always")
            .map(({ id }) => id);
        return (
            selectedValuesIds.length > 0 &&
            this.props.productTemplate._isArchivedCombination(selectedValuesIds)
        );
    }

    isMultiSelectionValid() {
        return this.validAttributeLineIds
            .filter((line) => line.attribute_id.display_type === "multi")
            .every((line) => {
                const quantities = this.state.attributes[line.id]?.quantities || {};
                return line.values().every((val) => {
                    const minQty = val.min_selectable ?? 0;
                    const maxQty = val.max_selectable ?? 1;
                    const qty = quantities[val.id] || 0;
                    return qty >= minQty && qty <= maxQty;
                });
            });
    }

    isValidCombination() {
        return (
            this.isMultiSelectionValid() &&
            !this.selectedValues.some((value) =>
                this.pos.doHaveConflictWith(value, this.selectedValues)
            )
        );
    }

    get title() {
        const overridedValues = {};
        const order = this.pos.getOrder();
        if (order) {
            if (order.pricelist_id) {
                overridedValues.pricelist = order.pricelist_id;
            }
            if (order.fiscal_position_id) {
                overridedValues.fiscalPosition = order.fiscal_position_id;
            }
        }

        overridedValues.priceExtra = this.priceExtra;
        // Extra price of dynamic variants not yet created
        overridedValues.priceExtra += this.selectedValues
            .filter((value) => !this.product && value.attribute_id.create_variant !== "no_variant")
            .reduce((acc, val) => acc + val.price_extra, 0);

        const product = this.product || this.props.productTemplate;
        const info = product.getTaxDetails({ overridedValues });
        const total = this.pos.formatCurrency(info?.raw_total_included_currency || 0.0);
        return `${this.props.productTemplate.display_name} | ${total}`;
    }
    get defaultCode() {
        const product = this.product || this.props.productTemplate;
        return product.default_code;
    }
    get showInfoBanner() {
        return this.props.productTemplate.is_storable;
    }
    get priceExtra() {
        return this.selectedValues
            .filter((value) => value.attribute_id.create_variant === "no_variant")
            .reduce((acc, val) => {
                if (val.attribute_id.display_type === "multi") {
                    const qty =
                        this.state.attributes[val.attribute_line_id.id]?.quantities?.[val.id] ?? 1;
                    return acc + val.getExtraPrice(qty);
                }
                return acc + val.price_extra;
            }, 0);
    }

    showExtraPrice = (value) => {
        if (!value.price_extra && !value.extra_price_after_free) {
            return false;
        }
        // Combo items add their extras on top of the combo price, always.
        if (this.props.comboItem || value.attribute_id.create_variant === "no_variant") {
            return true;
        }
        const pricelist = this.pos.getOrder()?.pricelist_id;
        const selectedIds = this.selectedValues
            .filter((val) => val.attribute_line_id.id !== value.attribute_line_id.id)
            .map(({ id }) => id);
        selectedIds.push(value.id);
        const variant = this.props.productTemplate.product_variant_ids.find(
            (product) =>
                product.product_template_variant_value_ids?.length > 0 &&
                product.product_template_variant_value_ids.every(({ id }) =>
                    selectedIds.includes(id)
                )
        );
        if (!pricelist || !variant) {
            return true;
        }
        const rule = pricelist.findBestRule(pricelist.getRulesByProductId(variant.id), 1);
        return !(rule && rule.compute_price === "fixed");
    };

    confirm() {
        this.props.getPayload(this.computePayload());
        this.props.close();
    }

    get validAttributeLineIds() {
        if (this.props.hideAlwaysVariants) {
            return this.attributes.filter((line) => line.attribute_id.create_variant !== "always");
        } else {
            return this.attributes;
        }
    }
}
