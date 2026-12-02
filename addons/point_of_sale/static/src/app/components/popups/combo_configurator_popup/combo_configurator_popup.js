import { Dialog } from "@web/core/dialog/dialog";
import { Component, onWillStart, proxy, useProps, t } from "@odoo/owl";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { QuantityButtons } from "@point_of_sale/app/components/buttons/quantity_buttons/quantity_buttons";
import { useService } from "@web/core/utils/hooks";
import { ProductProduct } from "@point_of_sale/app/models/product_product";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { ProductTemplate } from "@point_of_sale/app/models/product_template";
import { _t } from "@web/core/l10n/translation";

export class ComboConfiguratorPopup extends Component {
    static template = "point_of_sale.ComboConfiguratorPopup";
    static components = { ProductCard, Dialog, QuantityButtons };
    props = useProps({
        productTemplate: t.or([t.instanceOf(ProductProduct), t.instanceOf(ProductTemplate)]),
        getPayload: t.function(),
        close: t.function(),
        title: t.string().optional(),
        line: t.instanceOf(PosOrderline).optional(),
        // Combo parent lines to edit: each unit of each line is a configuration
        lines: t.array(t.instanceOf(PosOrderline)).optional(),
        values: t.object().optional(),
        // When set, the user can configure several combos at once (navigation, add, remove)
        // and the payload is a list of `{ items: [included, extra], originLineUuid }`.
        multiConfig: t.boolean().optional(false),
    });

    setup() {
        this.pos = usePos();
        this.ui = useService("ui");

        let configs;
        if (this.props.lines?.length) {
            configs = this.props.lines.flatMap((line) =>
                Array.from({ length: Math.max(1, Math.round(Math.abs(line.qty))) }, () =>
                    this.configFromLine(line)
                )
            );
        } else if (this.props.line) {
            configs = [this.configFromLine(this.props.line)];
        } else if (this.props.values) {
            const selected = Object.values(this.props.values).reduce((acc, value) => {
                for (const [key, val] of Object.entries(value)) {
                    if (key === "upsell") {
                        continue;
                    }
                    acc[val.combo_item.id] = (acc[val.combo_item.id] || 0) + val.qty;
                }
                return acc;
            }, {});
            configs = [this.makeConfig(selected, this.configurationFromValues)];
        } else {
            configs = [this.makeConfig()];
        }

        this.state = proxy({ configs, index: 0 });

        onWillStart(() => {
            this.state.configs.forEach((config) => this.autoSelectSingleChoices(config));
            if (!this.hasMultipleChoices() || this.autoConfirmApplicableCombo) {
                this.confirm();
            }
        });
    }

    /**
     * @param {Object} [selected] qty per combo item id
     * @param {Object} [configuration] attributes per combo item id
     * @param {string} [originLineUuid] combo parent line this configuration comes from
     */
    makeConfig(selected = {}, configuration = {}, originLineUuid = undefined) {
        const config = {
            qty: Object.fromEntries(
                this.props.productTemplate.combo_ids.map((combo) => [
                    combo.id,
                    Object.fromEntries(
                        combo.combo_item_ids.map((item) => [item.id, selected[item.id] || 0])
                    ),
                ])
            ),
            configuration,
            originLineUuid,
        };
        this.autoSelectSingleChoices(config);
        return config;
    }

    configFromLine(line) {
        const parentQty = Math.abs(line.qty) || 1;
        const selected = {};
        const configuration = {};
        for (const child of line.getAllLinesInCombo()) {
            if (!child.combo_item_id) {
                continue;
            }
            const itemId = child.combo_item_id.id;
            // Children quantities are proportional to the parent: keep the qty per combo unit
            selected[itemId] = (selected[itemId] || 0) + Math.abs(child.qty) / parentQty;
            configuration[itemId] = {
                attribute_value_ids: child.attribute_value_ids.map((a) => a.id),
                price_extra: child.extra_price,
                attribute_custom_values: child.custom_attribute_value_ids.reduce((acc, val) => {
                    acc[val.custom_product_template_attribute_value_id.id] = val.custom_value;
                    return acc;
                }, {}),
            };
        }
        return this.makeConfig(selected, configuration, line.uuid);
    }

    get currentConfig() {
        return this.state.configs[this.state.index];
    }

    get title() {
        if (this.props.title) {
            return this.props.title;
        }
        return this.props.productTemplate.display_name;
    }

    get configurationFromValues() {
        const values = this.props.values;
        const conf = {};
        const order = this.pos.getOrder();
        // Track already processed order lines
        order._usedComboLineUuids ||= new Set();
        order._comboLineUuidsToRemainingQty ||= new Map();
        for (const comboId in values) {
            for (const lineUuid in values[comboId]) {
                if (lineUuid === "upsell") {
                    continue;
                }
                const line = this.pos.models["pos.order.line"].getBy("uuid", lineUuid);
                order._comboLineUuidsToRemainingQty.set(lineUuid, line.qty);
            }
        }
        for (const comboId in values) {
            for (const lineUuid in values[comboId]) {
                if (lineUuid === "upsell" || order._usedComboLineUuids.has(lineUuid)) {
                    continue;
                }
                const line = this.pos.models["pos.order.line"].getBy("uuid", lineUuid);
                let remainingQty = order._comboLineUuidsToRemainingQty.get(lineUuid) || 0;
                remainingQty -= values[comboId][lineUuid].qty;
                order._comboLineUuidsToRemainingQty.set(lineUuid, remainingQty);
                if (remainingQty <= 0) {
                    order._usedComboLineUuids.add(lineUuid);
                }
                // Preserve distinct configurations when multiple lines reference the
                // same combo item but have different configuration details.
                conf[`${values[comboId][lineUuid].combo_item.id}_${lineUuid}`] = {
                    attribute_value_ids: line.attribute_value_ids.map((a) => a.id),
                    attribute_custom_values: Object.fromEntries(
                        line.custom_attribute_value_ids.map((c) => [
                            c.custom_product_template_attribute_value_id.id,
                            c.custom_value,
                        ])
                    ),
                    price_extra: line.price_extra,
                };
            }
        }
        return conf;
    }

    get autoConfirmApplicableCombo() {
        return (
            this.props.values &&
            this.isConfirmButtonEnabled() &&
            !Object.values(this.props.values).some((acc) => Object.keys(acc).includes("upsell"))
        );
    }

    shouldShowCombo(combo) {
        const items = combo.combo_item_ids;
        return items.length > 1 || combo.qty_max > 1 || items[0]?.product_id?.isConfigurable();
    }

    autoSelectSingleChoices(config = this.currentConfig) {
        this.props.productTemplate.combo_ids.forEach((combo) => {
            if (
                combo.combo_item_ids.length === 1 &&
                !combo.combo_item_ids[0].product_id.isConfigurable()
            ) {
                config.qty[combo.id][combo.combo_item_ids[0].id] = 1;
            }
        });
    }

    hasMultipleChoices() {
        return this.props.productTemplate.combo_ids.some((combo) => this.shouldShowCombo(combo));
    }

    isConfirmButtonEnabled() {
        return this.state.configs.every((config) => this.isConfigValid(config));
    }

    isConfigValid(config) {
        return Object.keys(config.qty).every((comboId) => {
            const combo = this.pos.models["product.combo"].get(comboId);
            return (
                combo.included_qty == 0 ||
                this.totalQuantityForCombo(comboId, config) >= combo.included_qty
            );
        });
    }

    formattedComboPrice(comboItem) {
        const extraPrice = comboItem.extra_price;
        if (this.pos.currency.isZero(extraPrice)) {
            return "";
        }
        const formattedPrice = this.pos.formatCurrency(Math.abs(extraPrice), this.pos.currency.id, {
            trailingZeros: false,
        });
        return extraPrice > 0 ? `+ ${formattedPrice}` : `- ${formattedPrice}`;
    }

    getSelectedComboItems(config = this.currentConfig) {
        const itemsIncluded = [];
        const itemsExtra = [];
        const comboFreeQtyTracker = {};
        const configurationKeys = Object.keys(config.configuration);
        Object.values(config.qty).forEach((comboItems) => {
            Object.entries(comboItems)
                .filter(([, qty]) => qty > 0)
                .forEach(([itemId, qty]) => {
                    const comboItemId = this.pos.models["product.combo.item"].get(itemId);
                    const comboId = comboItemId.combo_id.id;
                    const comboFreeQty = comboItemId.combo_id.included_qty;

                    if (!comboFreeQtyTracker[comboId]) {
                        comboFreeQtyTracker[comboId] = 0;
                    }

                    const idStr = String(comboItemId.id);
                    const comboConfigurationsKeys = configurationKeys.filter(
                        (key) => key === idStr || key.startsWith(`${idStr}_`)
                    );
                    if (comboConfigurationsKeys.length === 0) {
                        comboConfigurationsKeys.push(comboItemId.id);
                    }

                    // Build a map of qty per configuration key from values prop
                    const qtyPerKey = {};
                    if (this.props.values && comboConfigurationsKeys.length > 1) {
                        const values = this.props.values[comboId] || {};
                        for (const key of comboConfigurationsKeys) {
                            const lineUuid = String(key).substring(idStr.length + 1);
                            qtyPerKey[key] = values[lineUuid]?.qty || 0;
                        }
                    } else {
                        // Single configuration: all qty belongs to it
                        qtyPerKey[comboConfigurationsKeys[0]] = qty;
                    }

                    let remainingFreeQty = comboFreeQty - comboFreeQtyTracker[comboId];
                    for (const key of comboConfigurationsKeys) {
                        const keyQty = qtyPerKey[key] || 0;
                        if (keyQty <= 0) {
                            continue;
                        }
                        if (remainingFreeQty > 0) {
                            const includedQty = Math.min(keyQty, remainingFreeQty);
                            itemsIncluded.push({
                                combo_item_id: comboItemId,
                                configuration: config.configuration[key],
                                qty: includedQty,
                            });
                            comboFreeQtyTracker[comboId] += includedQty;
                            remainingFreeQty -= includedQty;
                            const extraQty = keyQty - includedQty;
                            if (extraQty > 0) {
                                itemsExtra.push({
                                    combo_item_id: comboItemId,
                                    configuration: config.configuration[key],
                                    qty: extraQty,
                                });
                            }
                        } else {
                            itemsExtra.push({
                                combo_item_id: comboItemId,
                                configuration: config.configuration[key],
                                qty: keyQty,
                            });
                        }
                    }
                });
        });

        return [itemsIncluded, itemsExtra];
    }

    async onClickProduct(product, combo_item) {
        const productTmpl = product.product_tmpl_id;
        const combo = combo_item.combo_id;
        if (
            !this.currentConfig.qty[combo.id][combo_item.id] &&
            this.pos.isProductSnoozed(productTmpl) &&
            !(await this.pos.canAddProductToCurrentOrder(productTmpl))
        ) {
            return;
        }
        if (productTmpl.needToConfigure()) {
            this.onClickConfigurableProduct(product, combo_item, combo);
        } else {
            this.onClickSimpleProduct(combo_item, combo);
        }
    }

    resetSingleQtyMaxCombo(combo, config = this.currentConfig) {
        if (combo.qty_max === 1) {
            for (const itemId in config.qty[combo.id]) {
                config.qty[combo.id][itemId] = 0;
            }
        }
    }

    async onClickSimpleProduct(combo_item, combo) {
        const config = this.currentConfig;
        this.resetSingleQtyMaxCombo(combo, config);
        if (this.totalQuantityForCombo(combo.id, config) < combo.qty_max) {
            config.qty[combo.id][combo_item.id] += 1;
        }
    }

    async onClickConfigurableProduct(product, combo_item, combo) {
        // Keep a reference: the user may navigate to another configuration meanwhile
        const config = this.currentConfig;
        const isSingleQtyChoice = combo.qty_max === 1;
        if (this.totalQuantityForCombo(combo.id, config) < combo.qty_max || isSingleQtyChoice) {
            if (config.qty[combo.id][combo_item.id] > 0 && !isSingleQtyChoice) {
                config.qty[combo.id][combo_item.id] += 1;
            } else {
                const originLine =
                    config.originLineUuid &&
                    this.pos.models["pos.order.line"].getBy("uuid", config.originLineUuid);
                const allLines = originLine?.getAllLinesInCombo() || [];
                const line = allLines
                    .filter((l) => l.combo_item_id)
                    .find((l) => l.combo_item_id.id === combo_item.id);

                const payload = await this.pos.openConfigurator(product.product_tmpl_id, {
                    hideAlwaysVariants: true,
                    forceVariantValue: product.product_template_variant_value_ids,
                    line,
                    comboItem: combo_item,
                });

                if (payload) {
                    this.resetSingleQtyMaxCombo(combo, config);
                    config.configuration[combo_item.id] = payload;
                    config.qty[combo.id][combo_item.id] = 1;
                }
            }
        }
    }

    confirm() {
        if (this.props.multiConfig) {
            this.props.getPayload(
                this.state.configs.map((config) => ({
                    items: this.getSelectedComboItems(config),
                    originLineUuid: config.originLineUuid,
                }))
            );
        } else {
            this.props.getPayload(this.getSelectedComboItems());
        }
        this.props.close();
    }

    showQuantityButtons(combo_item) {
        return (
            this.currentConfig.qty[combo_item.combo_id.id][combo_item.id] &&
            combo_item.combo_id.qty_max > 1
        );
    }

    setQuantity(combo_item, quantity) {
        //Make sure quantity is within the bounds [0, combo_id.qty_max]
        const combo_id = combo_item.combo_id;
        const config = this.currentConfig;
        const maxQtyAvailable =
            combo_id.qty_max -
            this.totalQuantityForCombo(combo_id.id, config) +
            config.qty[combo_id.id][combo_item.id];
        quantity = Math.max(0, Math.min(quantity, maxQtyAvailable));
        config.qty[combo_id.id][combo_item.id] = quantity;
    }

    totalQuantityForCombo(comboId, config = this.currentConfig) {
        return Object.values(config.qty[comboId]).reduce((total, qty) => total + qty, 0);
    }

    computeComboExtraPrice(combo, config = this.currentConfig) {
        const extraQty = this.totalQuantityForCombo(combo.id, config) - combo.included_qty;
        const extraQtyPrice = extraQty > 0 ? extraQty * combo.base_price : 0;

        const comboChoicesExtraPrices = combo.combo_item_ids.reduce((acc, comboItem) => {
            const qty = config.qty[combo.id][comboItem.id];
            const extraPrice = comboItem.extra_price;
            return acc + qty * extraPrice;
        }, 0);
        return extraQtyPrice + comboChoicesExtraPrices;
    }

    formatTotalPrice(productTemplate) {
        // Total of all the configurations
        const total = this.state.configs.reduce(
            (acc, config) =>
                acc +
                productTemplate.list_price +
                productTemplate.combo_ids.reduce(
                    (sum, combo) => sum + this.computeComboExtraPrice(combo, config),
                    0
                ),
            0
        );
        return this.pos.formatCurrency(total);
    }

    getSelectedComboItemsText(combo) {
        return combo.included_qty > 1
            ? `${Math.min(this.totalQuantityForCombo(combo.id), combo.included_qty)}/${
                  combo.included_qty
              }`
            : "1";
    }

    get showConfigNavigation() {
        return this.props.multiConfig || this.state.configs.length > 1;
    }

    get isLastConfig() {
        return this.state.index === this.state.configs.length - 1;
    }

    onClickPrevious() {
        if (this.state.index > 0) {
            this.state.index--;
        }
    }

    onClickNext() {
        if (!this.isLastConfig) {
            this.state.index++;
        }
    }

    onClickAddConfig() {
        const config = this.makeConfig();
        this.autoSelectSingleChoices(config);
        this.state.configs.push(config);
        this.state.index = this.state.configs.length - 1;
    }

    onClickRemoveConfig() {
        if (this.state.configs.length <= 1) {
            return;
        }
        this.state.configs.splice(this.state.index, 1);
        this.state.index = Math.min(this.state.index, this.state.configs.length - 1);
    }

    get saveText() {
        return this.props.line || this.props.lines?.length ? _t("Save") : _t("Add to order");
    }
}
