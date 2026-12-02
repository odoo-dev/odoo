import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { Component, computed, usePlugin } from "@odoo/owl";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";
import { ComboGroupOrderline } from "@point_of_sale/app/components/orderline/combo_group_orderline";
import { ComboSetOrderline } from "@point_of_sale/app/components/orderline/combo_set_orderline";
import { useService } from "@web/core/utils/hooks";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { NumberPopup } from "@point_of_sale/app/components/popups/number_popup/number_popup";
import { parseFloat } from "@web/views/fields/parsers";
import { OrderDisplay } from "@point_of_sale/app/components/order_display/order_display";
import { ChoseComboPopup } from "@point_of_sale/app/components/popups/chose_combo_popup/chose_combo_popup";
import { PosNumberBufferPlugin } from "@point_of_sale/app/plugins/pos_number_buffer_plugin";

export class OrderSummary extends Component {
    static template = "point_of_sale.OrderSummary";
    static components = {
        Orderline,
        ComboGroupOrderline,
        ComboSetOrderline,
        OrderDisplay,
    };

    setup() {
        this.numberBuffer = usePlugin(PosNumberBufferPlugin);
        this.dialog = useService("dialog");
        this.pos = usePos();

        this.numberBuffer.use({
            triggerAtInput: (...args) => this.updateSelectedOrderline(...args),
            useWithBarcode: true,
        });
    }

    // We update the potential combos when the order changes
    // or the quantity of the items changes.
    potentialCombos = computed(() =>
        this.pos.comboSuggestion.getApplicableProductCombo(this.currentOrder, "limited")
    );

    get currentOrder() {
        return this.pos.getOrder();
    }

    /**
     * How to display the combo sets of the order: the sets of a same group (see
     * `PosOrder.getComboGroupLines`) are displayed as one line by the first set of the group
     * (header, then each set followed by its children), the other lines of the group
     * display nothing. Groups made of a single combo set are displayed as usual.
     *
     * @returns {{ groups: Map, hidden: Set }} `groups` maps the first set of each group to
     * the group, `hidden` contains the other lines of the groups
     */
    get comboDisplay() {
        const groups = new Map();
        const hidden = new Set();
        for (const line of this.currentOrder.lines) {
            if (!line.combo_line_ids.length || groups.has(line) || hidden.has(line)) {
                continue;
            }
            const group = this.currentOrder.getComboGroupLines(line);
            if (group.length === 1) {
                continue;
            }
            groups.set(group[0], group);
            for (const comboSet of group) {
                if (comboSet !== group[0]) {
                    hidden.add(comboSet);
                }
                comboSet.combo_line_ids.forEach((child) => hidden.add(child));
            }
        }
        return { groups, hidden };
    }

    clickLine(ev, orderline) {
        ev.stopPropagation();
        this.numberBuffer.reset();

        if (!orderline.isSelected() || this.currentOrder.getSelectedComboGroup()) {
            this.pos.selectOrderLine(this.currentOrder, orderline);
        } else {
            this.pos.getOrder().uiState.selected_orderline_uuid = null;
        }
    }

    clickComboGroup(ev, line) {
        ev.stopPropagation();
        this.numberBuffer.reset();
        const order = this.currentOrder;
        if (order.getSelectedComboGroup()?.includes(line)) {
            order.uiState.selected_orderline_uuid = null;
            order.uiState.selected_combo_group_uuid = undefined;
        } else {
            order.selectComboGroup(line);
        }
    }

    async onOrderlineLongPress(ev, orderline) {
        const order = this.currentOrder;
        order.assertEditable();

        // If combo line, edit its parent instead
        if (orderline.combo_parent_id) {
            orderline = orderline.combo_parent_id;
        }

        // Prevent if already sent to kitchen
        if (typeof order.id === "number") {
            if (orderline.prep_line_ids.length > 0 || orderline.isComboSentToKitchen()) {
                this.dialog.add(AlertDialog, {
                    title: _t("Cannot edit orderline"),
                    body: _t(
                        "This orderline has already been sent to the kitchen and cannot be edited."
                    ),
                });
                return false;
            }
        }

        // Combo: all the combo sets displayed together are edited at once
        if (orderline.combo_line_ids.length) {
            return await this.pos.editComboGroup(order, orderline);
        }

        // Init orderline
        const productTemplate = orderline.product_id.product_tmpl_id;
        const values = {
            product_tmpl_id: productTemplate,
            product_id: orderline.product_id,
            qty: orderline.qty,
            price_extra: 0,
        };

        // Configurable product
        const beforeValues = { ...values };
        const keepGoing = await this.pos.handleConfigurableProduct(
            values,
            productTemplate,
            {
                line: orderline,
            },
            true
        );
        if (keepGoing === false) {
            return false;
        }

        if (JSON.stringify(values) === JSON.stringify(beforeValues)) {
            return false;
        }

        // Price unit
        this.pos.handlePriceUnit(values, order, undefined);

        // Update orderline
        if (values.attribute_value_ids !== undefined) {
            orderline.attribute_value_ids = values.attribute_value_ids.map((a) => a[1]);
        }
        if (values.custom_attribute_value_ids !== undefined) {
            const createManyCustomAttributeValues = values.custom_attribute_value_ids.map(
                (a) => a[1]
            );
            orderline.custom_attribute_value_ids = this.pos.models[
                "product.attribute.custom.value"
            ].createMany(createManyCustomAttributeValues);
        }
        orderline.price_extra = values.price_extra;
        orderline.qty = values.qty;
        if (values.product_id) {
            orderline.product_id = values.product_id;
        }
        if (values.price_unit !== undefined) {
            orderline.price_unit = values.price_unit;
        }
        orderline.setFullProductName();

        // Try to merge the orderline
        this.pos.tryMergeOrderline(order, orderline, orderline.price_type !== "manual");
        return true;
    }

    async updateSelectedOrderline({ buffer, key }) {
        const order = this.pos.getOrder();
        const selectedLine = order.getSelectedOrderline();
        // On the header of a group of combos, only the discount can be changed
        if (order.getSelectedComboGroup() && this.pos.numpadMode !== "discount") {
            this.numberBuffer.reset();
            return;
        }
        if (key == "-" && !this.pos.accessRight.canNegateQuantity) {
            this.numberBuffer.reset();
            return;
        }
        // Handling negation of value on first input
        if (buffer === "-0" && key == "-") {
            if (this.pos.numpadMode === "quantity" && !selectedLine.refunded_orderline_id) {
                buffer = selectedLine.getQuantity() * -1;
            } else if (this.pos.numpadMode === "discount") {
                buffer = selectedLine.getDiscount() * -1;
            } else if (this.pos.numpadMode === "price") {
                buffer = selectedLine.product_id.to_weight
                    ? selectedLine.getDisplayPriceFromQuantity(selectedLine.getQuantity() * -1)
                    : selectedLine.displayPriceUnitNoDiscount * -1;
            }
            this.numberBuffer.state.buffer = buffer.toString();
        }
        // This validation must not be affected by `disallowLineQuantityChange`
        if (selectedLine && selectedLine.isTipLine() && this.pos.numpadMode !== "price") {
            /**
             * You can actually type numbers from your keyboard, while a popup is shown, causing
             * the number buffer storage to be filled up with the data typed. So we force the
             * clean-up of that buffer whenever we detect this illegal action.
             */
            this.numberBuffer.reset();
            if (key === "Backspace") {
                this._setValue("remove");
            } else {
                this.dialog.add(AlertDialog, {
                    title: _t("Cannot modify a tip"),
                    body: _t("Customer tips, cannot be modified directly"),
                });
            }
            return;
        }

        if (selectedLine?.isServiceFeeLine() && order.preset_id?.service_fee_type !== "fixed") {
            this.numberBuffer.reset();
            if (key === "Backspace") {
                this.dialog.add(AlertDialog, {
                    title: _t("Cannot modify a service fee"),
                    body: _t("Service fees cannot be modified from the order."),
                });
            }
            return;
        }

        if (
            selectedLine &&
            this.pos.numpadMode === "quantity" &&
            this.pos.disallowLineQuantityChange()
        ) {
            await this._showDecreaseQuantityPopup();
            if (selectedLine.getQuantity() === 0) {
                this._setValue("remove");
            }
            return;
        } else if (
            selectedLine &&
            this.pos.numpadMode === "discount" &&
            this.pos.restrictLineDiscountChange()
        ) {
            this.numberBuffer.reset();
            const inputNumber = await makeAwaitable(this.dialog, NumberPopup, {
                startingValue: selectedLine.getDiscount() || 10,
                title: _t("Set the new discount"),
            });
            if (inputNumber) {
                await this.setDiscount(selectedLine, inputNumber);
            }
            return;
        } else if (
            selectedLine &&
            this.pos.numpadMode === "price" &&
            this.pos.restrictLinePriceChange()
        ) {
            this.numberBuffer.reset();
            const inputNumber = await makeAwaitable(this.dialog, NumberPopup, {
                startingValue: selectedLine.prices.total_excluded_currency,
                title: _t("Set the new price"),
            });
            if (inputNumber) {
                await this.setLinePrice(selectedLine, inputNumber);
            }
            return;
        }
        const val = buffer === null ? "remove" : buffer;
        this._setValue(val);
        if (val == "remove") {
            this.numberBuffer.reset();
            this.pos.numpadMode = "quantity";
        }
    }

    _setValue(val) {
        const { numpadMode } = this.pos;
        let selectedLine = this.currentOrder.getSelectedOrderline();
        if (selectedLine) {
            if (numpadMode === "quantity") {
                if (selectedLine.combo_parent_id) {
                    selectedLine = selectedLine.combo_parent_id;
                }
                if (val === "remove") {
                    this.currentOrder.removeOrderline(selectedLine);
                } else {
                    const result = selectedLine.setQuantity(
                        val,
                        Boolean(selectedLine.combo_line_ids?.length)
                    );
                    if (result !== true) {
                        this.dialog.add(AlertDialog, result);
                        this.numberBuffer.reset();
                    }
                }
            } else if (numpadMode === "discount" && val !== "remove") {
                if (selectedLine.combo_parent_id) {
                    selectedLine = selectedLine.combo_parent_id;
                }
                this.setDiscount(selectedLine, val);
            } else if (numpadMode === "price" && val !== "remove") {
                this.setLinePrice(selectedLine, val);
            }
        }
    }

    /**
     * Set the discount of `line`, or of all the combo sets of the selected group of combos.
     */
    async setDiscount(line, val) {
        const lines = this.currentOrder.getSelectedComboGroup() || [line];
        // Start all the updates at once: the sets must not be seen with different discounts
        // (they would no longer be grouped) by a following numpad input.
        await Promise.all(lines.map((l) => this.pos.setDiscountFromUI(l, val)));
    }

    async setLinePrice(line, price) {
        line.price_type = "manual";
        const parsedPrice = typeof price === "number" ? price : parseFloat(price);

        if (line.product_id.to_weight) {
            const val = line.getQuantityFromDisplayPrice(parsedPrice);
            line.setQuantity(val, false);
        } else {
            price = line.getUnitPriceFromDisplayPrice(parsedPrice);
            line.setUnitPrice(price);
        }
    }

    /**
     * @param {Object} [options={}]
     * @param {(value: string) => string} [options.formatDisplayedValue]
     * @param {(value: string) => string} [options.parseQuantityValue]
     */
    async _showDecreaseQuantityPopup(options = {}) {
        this.numberBuffer.reset();
        let inputNumber = await makeAwaitable(this.dialog, NumberPopup, {
            title: _t("Set the new quantity"),
            formatDisplayedValue: options.formatDisplayedValue,
        });
        if (inputNumber) {
            inputNumber = options.parseQuantityValue
                ? options.parseQuantityValue(inputNumber)
                : inputNumber;
            const newQuantity = inputNumber && inputNumber !== "" ? parseFloat(inputNumber) : null;
            return await this.updateQuantityNumber(newQuantity);
        }
    }
    async updateQuantityNumber(newQuantity) {
        if (newQuantity !== null) {
            let selectedLine = this.currentOrder.getSelectedOrderline();
            if (selectedLine.combo_parent_id) {
                selectedLine = selectedLine.combo_parent_id;
            }
            const currentQuantity = selectedLine.getQuantity();
            if (newQuantity >= currentQuantity) {
                selectedLine.setQuantity(newQuantity, Boolean(selectedLine.combo_line_ids?.length));
            } else if (newQuantity >= selectedLine.uiState.savedQuantity) {
                await this.handleDecreaseUnsavedLine(newQuantity);
            } else {
                await this.handleDecreaseLine(newQuantity);
            }
            return true;
        }
        return false;
    }
    async handleDecreaseUnsavedLine(newQuantity) {
        let selectedLine = this.currentOrder.getSelectedOrderline();
        if (selectedLine.combo_parent_id) {
            selectedLine = selectedLine.combo_parent_id;
        }
        const decreaseQuantity = selectedLine.getQuantity() - newQuantity;
        selectedLine.setQuantity(newQuantity, Boolean(selectedLine.combo_line_ids?.length));
        return decreaseQuantity;
    }
    async handleDecreaseLine(newQuantity) {
        let selectedLine = this.currentOrder.getSelectedOrderline();
        if (selectedLine.combo_parent_id) {
            selectedLine = selectedLine.combo_parent_id;
        }
        let current_saved_quantity = selectedLine.uiState.savedQuantity;
        const decreaseLineUuid = selectedLine.uiState.decreaseLineUuid;
        if (decreaseLineUuid) {
            const decreaseLine = this.currentOrder.lines.find(
                (line) => line.uuid === decreaseLineUuid
            );
            if (decreaseLine) {
                current_saved_quantity += decreaseLine.qty;
            }
        }
        const newLine = this.getNewLine();
        const decreasedQuantity = current_saved_quantity - newQuantity;
        if (decreasedQuantity != 0) {
            newLine.setQuantity(-decreasedQuantity + newLine.getQuantity(), true);
        }
        if (newLine !== selectedLine && selectedLine.uiState.savedQuantity != 0) {
            selectedLine.setQuantity(
                selectedLine.uiState.savedQuantity,
                Boolean(selectedLine.combo_line_ids?.length)
            );
        }
        return decreasedQuantity;
    }
    getNewLine() {
        let selectedLine = this.currentOrder.getSelectedOrderline();
        if (selectedLine.combo_parent_id) {
            selectedLine = selectedLine.combo_parent_id;
        }
        let newLine = selectedLine;
        if (selectedLine.uiState.savedQuantity != 0) {
            const existingUuid = selectedLine.uiState.decreaseLineUuid;
            if (existingUuid) {
                const existing = selectedLine.order_id.lines.find(
                    (line) => line.uuid === existingUuid
                );
                if (existing) {
                    return existing;
                }
            }
            const data = selectedLine.serializeForORM({ keepCommands: true });
            delete data.uuid;
            newLine = this.pos.models["pos.order.line"].create(
                {
                    ...data,
                    order_id: selectedLine.order_id,
                    refunded_orderline_id: selectedLine.refunded_orderline_id,
                },
                false,
                true
            );
            newLine.setQuantity(0);
            selectedLine.uiState.decreaseLineUuid = newLine.uuid;
        }
        return newLine;
    }
    get isComboApplicable() {
        return this.potentialCombos().length > 0;
    }
    get bestComboName() {
        const combos = this.potentialCombos();
        let name = `
            ${combos[0].quantity} ${combos[0].product.display_name}`;
        if (combos.length > 1) {
            name = _t("%s + Others", name);
        }
        return name;
    }
    async applyBestCombo(keepOpen = false) {
        let comboToApply = false;
        const bestPotentialCombos = this.pos.comboSuggestion.getPotentialCombos(this.currentOrder);
        if (bestPotentialCombos.length > (keepOpen ? 0 : 1)) {
            comboToApply = await makeAwaitable(this.dialog, ChoseComboPopup, {
                potentialCombos: bestPotentialCombos,
            });
        } else if (bestPotentialCombos.length === 1) {
            comboToApply = bestPotentialCombos[0];
        }
        if (comboToApply) {
            // Apply the exact suggestion selected by the user.
            await this.pos.createComboFromLines(
                comboToApply.product.product_tmpl_id,
                comboToApply.combinations
            );
            // If more combo applicable left, keep popup opened
            await this.applyBestCombo(true);
        }
    }
}
