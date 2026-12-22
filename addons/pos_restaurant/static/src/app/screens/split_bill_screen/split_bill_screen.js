import { Component, onWillDestroy, useProps, proxy, signal, t } from "@odoo/owl";
import { OrderDisplay } from "@point_of_sale/app/components/order_display/order_display";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";
import { PriceFormatter } from "@point_of_sale/app/components/price_formatter/price_formatter";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { useRouterParamsChecker } from "@point_of_sale/app/hooks/pos_router_hook";
import { PartnerList } from "@point_of_sale/app/screens/partner_list/partner_list";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { useDraggable } from "@web/core/utils/draggable";
import { _t } from "@web/core/l10n/translation";
import { localeCompare } from "@web/core/l10n/utils";
import { registry } from "@web/core/registry";

const GUEST_COLOR_COUNT = 11;

export class SplitBillScreen extends Component {
    static template = "pos_restaurant.SplitBillScreen";
    static components = { Orderline, OrderDisplay, PriceFormatter };

    props = useProps({
        disallow: t.boolean().optional(),
        orderUuid: t.string(),
    });

    root = signal.ref();

    setup() {
        this.pos = usePos();
        this.ui = this.pos.ui;
        this.guests = proxy([]);
        this.state = proxy({ activeGuestIndex: 0, dropGuestIndex: null });
        this.isTransferred = false;

        useRouterParamsChecker(this.constructor.name);
        if (this.currentOrder) {
            this.restoreGuests();
            this.selectGuest(0);
        }
        useDraggable({
            ref: this.root,
            elements: ".o_split_draggable",
            onDragStart: ({ addStyle, element, x, y }) => {
                if (element.classList.contains("o_split_line_card")) {
                    const { left, top } = element.getBoundingClientRect();
                    addStyle(element, {
                        transform: "scale(0.5) rotate(-2deg)",
                        "transform-origin": `${x - left}px ${y - top}px`,
                    });
                }
            },
            onDrag: ({ x, y }) => {
                this.state.dropGuestIndex = this.getGuestIndexAt(x, y);
            },
            onDrop: ({ element, x, y }) => this.onDropLine(element, x, y),
            onDragEnd: () => {
                this.state.dropGuestIndex = null;
            },
        });

        onWillDestroy(() => {
            // Removing on all lines because the current order change during the split
            this.pos.models["pos.order.line"].map((l) => (l.uiState.splitQty = false));
        });
    }

    get currentOrder() {
        return this.pos.getOrder();
    }

    get orderlines() {
        return this.currentOrder.getOrderlines();
    }

    get newOrderPrice() {
        return Object.values(this.priceTracker).reduce((a, b) => a + b, 0);
    }

    getNumberOfProducts(qtyTracker = this.qtyTracker) {
        return Object.values(qtyTracker).reduce((a, b) => a + b, 0);
    }

    addGuest(number = Math.max(0, ...this.guests.map((guest) => guest.number)) + 1) {
        this.guests.push({ number, partnerId: false, qtyTracker: {}, priceTracker: {} });
        return this.guests.at(-1);
    }

    restoreGuests() {
        const order = this.currentOrder;
        const savedGuests = order.uiState.splitGuests;
        delete order.uiState.splitGuests;
        if (savedGuests && this.areSavedGuestsValid(savedGuests)) {
            for (const { number, partnerId, qtyTracker } of savedGuests) {
                const guest = this.addGuest(number);
                guest.partnerId = partnerId;
                for (const [uuid, qty] of Object.entries(qtyTracker)) {
                    guest.qtyTracker[uuid] = qty;
                    guest.priceTracker[uuid] = this.getSplitPrice(this.getLine(uuid), qty);
                }
            }
            return;
        }
        this.addGuest();
        this.addGuest();
    }

    // The order can be edited between two visits of the screen.
    areSavedGuestsValid(savedGuests) {
        const assignedQty = {};
        for (const { qtyTracker } of savedGuests) {
            for (const [uuid, qty] of Object.entries(qtyTracker)) {
                assignedQty[uuid] = (assignedQty[uuid] || 0) + qty;
            }
        }
        return Object.entries(assignedQty).every(([uuid, qty]) => {
            const line = this.getLine(uuid);
            return line && qty <= line.getQuantity();
        });
    }

    saveOtherGuests(order) {
        const otherGuests = this.guests.filter(
            (guest, index) =>
                index !== this.state.activeGuestIndex &&
                (this.getNumberOfProducts(guest.qtyTracker) || guest.partnerId)
        );
        if (otherGuests.length) {
            order.uiState.splitGuests = otherGuests.map(({ number, partnerId, qtyTracker }) => ({
                number,
                partnerId,
                qtyTracker: { ...qtyTracker },
            }));
        }
    }

    selectGuest(index) {
        const guest = this.guests[index];
        this.state.activeGuestIndex = index;
        this.qtyTracker = guest.qtyTracker;
        this.priceTracker = guest.priceTracker;
        this.refreshLinesQtyStr();
    }

    getGuestLabel(guest) {
        return _t("Guest %s", guest.number);
    }

    getGuestName(guest) {
        return this.getGuestPartner(guest)?.name || this.getGuestLabel(guest);
    }

    getGuestInitials(guest) {
        const words = (this.getGuestPartner(guest)?.name || "").split(/\s+/).filter(Boolean);
        if (!words.length) {
            return String(guest.number);
        }
        return words
            .slice(0, 2)
            .map((word) => word[0].toUpperCase())
            .join("");
    }

    getGuestPartner(guest) {
        return guest.partnerId && this.pos.models["res.partner"].get(guest.partnerId);
    }

    async selectGuestPartner(index) {
        const guest = this.guests[index];
        const partner = await makeAwaitable(this.pos.dialog, PartnerList, {
            partner: this.getGuestPartner(guest) || null,
        });
        if (partner !== undefined) {
            guest.partnerId = partner?.id || false;
        }
    }

    clearGuestPartner(index) {
        this.guests[index].partnerId = false;
    }

    applyGuestPartner(order, guest) {
        const partner = this.getGuestPartner(guest);
        if (partner) {
            order.setPartner(partner);
        }
    }

    getActiveGuest() {
        return this.guests[this.state.activeGuestIndex];
    }

    getGuestColor(guest) {
        return ((guest.number - 1) % GUEST_COLOR_COUNT) + 1;
    }

    getGuestTotal(guest) {
        return Object.values(guest.priceTracker).reduce((a, b) => a + b, 0);
    }

    getGuestLines(guest) {
        return this.orderlines.filter(
            (line) => guest.qtyTracker[line.uuid] > 0 && this.getSplitGroup(line)[0] === line
        );
    }

    getLineGuests(line) {
        return this.guests
            .filter((guest) => guest.qtyTracker[line.uuid] > 0)
            .map((guest) => ({ guest, qty: guest.qtyTracker[line.uuid] }));
    }

    // The draggable hook disables pointer events on the body while dragging, so
    // the guest under the pointer is found from the card positions.
    getGuestIndexAt(x, y) {
        const isUnderPointer = (el) => {
            const { left, right, top, bottom } = el.getBoundingClientRect();
            return x >= left && x <= right && y >= top && y <= bottom;
        };
        const guestsEl = this.root()?.querySelector(".o_split_guests");
        if (!guestsEl || !isUnderPointer(guestsEl)) {
            return null;
        }
        const guestEl = [...guestsEl.querySelectorAll(".o_split_guest")].find(isUnderPointer);
        return guestEl ? Number(guestEl.dataset.guestIndex) : null;
    }

    getLine(uuid) {
        return this.currentOrder.lines.find((line) => line.uuid === uuid);
    }

    // Lines that always go to the same guest together; the first one is shown on the guest.
    getSplitGroup(line) {
        return line.getAllLinesInCombo();
    }

    isSplittableLine(line) {
        const productId = line.product_id.id;
        return (
            productId !== this.pos.config.discount_product_id?.id &&
            productId !== this.currentOrder.preset_id?.service_fee_product_id?.id
        );
    }

    getLineImageUrl(line) {
        return this.pos.config.show_product_images && line.product_id.product_tmpl_id.getImageUrl();
    }

    getSplitPrice(line, qty) {
        return line.qty ? (line.prices.total_included / line.qty) * qty : 0;
    }

    getUnassignedQty(line) {
        const assignedQty = this.guests.reduce(
            (sum, guest) => sum + (guest.qtyTracker[line.uuid] || 0),
            0
        );
        return line.getQuantity() - assignedQty;
    }

    getAvailableQty(line) {
        return this.getUnassignedQty(line) + (this.qtyTracker[line.uuid] || 0);
    }

    getUnassignedTotal() {
        return this.orderlines
            .filter((line) => this.isSplittableLine(line))
            .reduce((sum, line) => sum + this.getSplitPrice(line, this.getUnassignedQty(line)), 0);
    }

    hasUnassignedLines() {
        return this.orderlines.some(
            (line) => this.isSplittableLine(line) && this.getUnassignedQty(line) > 0
        );
    }

    hasAssignedLines() {
        return this.guests.some((guest) => this.getNumberOfProducts(guest.qtyTracker));
    }

    onDropLine(element, x, y) {
        const line = this.getLine(element.dataset.lineUuid);
        if (!line) {
            return;
        }
        const targetIndex = this.getGuestIndexAt(x, y);
        const { guestIndex } = element.dataset;
        if (guestIndex === undefined) {
            if (targetIndex !== null) {
                this.assignLine(line, targetIndex);
            }
        } else if (Number(guestIndex) !== targetIndex) {
            this.moveLine(line, Number(guestIndex), targetIndex);
        }
    }

    assignLine(line, guestIndex) {
        this.selectGuest(guestIndex);
        if (this.getUnassignedQty(line) > 0) {
            this.onClickLine(line);
        }
    }

    moveLine(line, fromIndex, toIndex = null) {
        const fromGuest = this.guests[fromIndex];
        const toGuest = toIndex === null ? null : this.guests[toIndex];
        for (const groupLine of this.getSplitGroup(line)) {
            const uuid = groupLine.uuid;
            const qty = fromGuest.qtyTracker[uuid];
            if (!qty) {
                continue;
            }
            delete fromGuest.qtyTracker[uuid];
            delete fromGuest.priceTracker[uuid];
            if (toGuest) {
                toGuest.qtyTracker[uuid] = (toGuest.qtyTracker[uuid] || 0) + qty;
                toGuest.priceTracker[uuid] = this.getSplitPrice(
                    groupLine,
                    toGuest.qtyTracker[uuid]
                );
            }
        }
        this.refreshLinesQtyStr();
    }

    onClickLine(line) {
        const lines = line.getAllLinesInCombo();
        const comboRootLine = lines[0];
        const rootQty = comboRootLine.getQuantity();

        for (const line of lines) {
            const maxQty = this.getAvailableQty(line);
            const uuid = line.uuid;
            const currentQty = this.qtyTracker[uuid] || 0;

            if (!line.isPosGroupable() && !line.isPartOfCombo()) {
                this.qtyTracker[uuid] = currentQty === maxQty ? 0 : maxQty;
            } else {
                const selectedQty =
                    line.combo_parent_id && rootQty ? line.getQuantity() / rootQty : 1;

                const nextQty =
                    currentQty === maxQty ? 0 : Math.min(currentQty + selectedQty, maxQty);

                this.qtyTracker[uuid] = nextQty;
            }
            this.priceTracker[uuid] = this.getSplitPrice(line, this.qtyTracker[uuid]);
            this.setLineQtyStr(line);
        }
    }

    _getOrderName(order) {
        return order.table_id?.table_number.toString() || order.floatingOrderName || "";
    }

    _getLatestOrderNameStartingWith(name) {
        return (
            this.pos
                .getOpenOrders()
                .map((order) => this._getOrderName(order))
                .filter((orderName) => orderName.slice(0, -1) === name)
                .sort((a, b) => localeCompare(a.slice(-1), b.slice(-1)))
                .at(-1) || name
        );
    }

    _getSplitOrderName(originalOrderName) {
        const latestOrderName = this._getLatestOrderNameStartingWith(originalOrderName);
        if (latestOrderName === originalOrderName) {
            return `${originalOrderName}B`;
        }
        const lastChar = latestOrderName[latestOrderName.length - 1];
        if (lastChar === "Z") {
            throw new Error("You cannot split the order into more than 26 parts!");
        }
        const nextChar = String.fromCharCode(lastChar.charCodeAt(0) + 1);
        return `${latestOrderName.slice(0, -1)}${nextChar}`;
    }

    get totOrderQty() {
        return this.currentOrder.lines.reduce(
            (sum, line) => sum + (line.isGlobalDiscountApplicable() ? line.qty : 0),
            0
        );
    }

    async paySplittedOrder() {
        const totalQty = this.totOrderQty;
        const selectedQty = this.getNumberOfProducts();

        if (selectedQty > 0 && selectedQty < totalQty) {
            const originalOrder = this.currentOrder;
            this.saveOtherGuests(originalOrder);
            await this.createSplittedOrder();
            originalOrder.setScreenData({ name: "SplitBillScreen" });
        } else {
            this.applyGuestPartner(this.currentOrder, this.getActiveGuest());
        }
        this.pos.pay();
    }

    payGuest(index) {
        this.selectGuest(index);
        return this.paySplittedOrder();
    }

    async transferSplittedOrder(event) {
        // Prevents triggering the 'startTransferOrder' event listener
        event.stopPropagation();
        const totalQty = this.totOrderQty;
        const selectedQty = this.getNumberOfProducts();
        if (selectedQty > 0 && selectedQty !== totalQty) {
            this.isTransferred = true;
            await this.createSplittedOrder();
        }
        this.pos.startTransferOrder();
    }
    async handleDiscountLines(originalOrder, newOrder) {
        const { value, type } = originalOrder.globalDiscountPc;
        if (value) {
            await this.pos.applyDiscount(value, type, originalOrder);
            if (!this.isTransferred) {
                await this.pos.applyDiscount(value, type, newOrder);
            }
        }
    }

    async handleServiceFeeLines(originalOrder, newOrder) {
        if (originalOrder.preset_id?.service_fee) {
            originalOrder.recomputeServiceFees();
            if (!this.isTransferred) {
                newOrder.recomputeServiceFees();
            }
        }
    }

    // Used to override inside `pos_restaurant_deposit`
    linkSplitLines(_newLines) {}

    async createSplittedOrder() {
        const originalOrder = this.currentOrder;
        const { newOrder, prepLinePairs } = await this._splitLinesToNewOrder(
            originalOrder,
            this.qtyTracker
        );
        this.applyGuestPartner(newOrder, this.getActiveGuest());
        await this.pos.syncAllOrders({ orders: [originalOrder, newOrder] });
        await this.pos.onPrepLinesSynced(prepLinePairs);
        this._openSplitOrder(originalOrder, newOrder);
        return newOrder;
    }

    // The last guest keeps the original order when nothing is left on it.
    async splitByGuests() {
        const originalOrder = this.currentOrder;
        const guests = this.guests.filter((guest) => this.getNumberOfProducts(guest.qtyTracker));
        if (guests.length && !this.hasUnassignedLines()) {
            this.applyGuestPartner(originalOrder, guests.pop());
        }
        if (!guests.length) {
            this.back();
            return;
        }
        const newOrders = [];
        const prepLinePairs = [];
        for (const guest of guests) {
            const split = await this._splitLinesToNewOrder(originalOrder, guest.qtyTracker);
            this.applyGuestPartner(split.newOrder, guest);
            newOrders.push(split.newOrder);
            prepLinePairs.push(...split.prepLinePairs);
        }
        await this.pos.syncAllOrders({ orders: [originalOrder, ...newOrders] });
        await this.pos.onPrepLinesSynced(prepLinePairs);
        this._openSplitOrder(originalOrder, newOrders[0]);
    }

    _openSplitOrder(originalOrder, newOrder) {
        originalOrder.setScreenData({ name: "ProductScreen" });
        this.pos.selectedOrderUuid = null;
        this.pos.setOrder(newOrder);
        this.back();
    }

    async _splitLinesToNewOrder(originalOrder, qtyTracker) {
        const curOrderUuid = originalOrder.uuid;
        const originalOrderName = this._getOrderName(originalOrder);
        const newOrderName = this._getSplitOrderName(originalOrderName);

        const newOrder = this.pos.createNewOrder({
            preset_id: originalOrder.preset_id,
            preset_time: originalOrder.preset_time,
            fiscal_position_id: originalOrder.fiscal_position_id,
        });
        const prepOrder = originalOrder.prep_order_ids?.length
            ? this.pos.models["pos.prep.order"].create({
                  pos_order_id: newOrder,
              })
            : null;
        newOrder.setPricelist(originalOrder.pricelist_id);
        newOrder.floating_order_name = newOrderName;
        newOrder.uiState.splittedOrderUuid = curOrderUuid;
        originalOrder.uiState.splittedOrderUuid = newOrder.uuid;

        // Create lines for the new order
        const comboMap = new Map();
        const newLines = new Map();
        const lineToDel = [];
        const newCourses = new Map();
        const prepLinePairs = [];
        for (const line of originalOrder.lines) {
            if (qtyTracker[line.uuid]) {
                let newCourse;
                if (line.course_id) {
                    // Create courses in the new order
                    const { course_id: oldCourse } = line;
                    const courseIndex = oldCourse.index;
                    newCourse = newCourses.get(courseIndex);
                    if (!newCourse) {
                        newCourse = this.pos.models["restaurant.order.course"].create({
                            order_id: newOrder,
                            index: courseIndex,
                            name: _t("Course ") + courseIndex,
                        });
                        newCourses.set(courseIndex, newCourse);
                    }
                }
                const data = { ...line.raw };

                // Combo lines will be relinked by the children
                delete data.combo_line_ids;
                delete data.uuid;
                delete data.id;
                delete data.prep_line_ids;
                const newLine = this.pos.models["pos.order.line"].create(
                    {
                        ...data,
                        qty: qtyTracker[line.uuid],
                        order_id: newOrder.id,
                        course_id: newCourse?.id,
                    },
                    false,
                    true
                );

                newLine.setHasChange(false);
                newLines.set(line, newLine);

                if (line.combo_line_ids.length > 0) {
                    for (const comboLine of line.combo_line_ids) {
                        comboMap.set(comboLine.uuid, newLine);
                    }
                }

                if (line.combo_parent_id) {
                    newLine.combo_parent_id = comboMap.get(line.uuid);
                }

                if (line.getQuantity() === qtyTracker[line.uuid]) {
                    lineToDel.push(line);
                } else {
                    const newQty = line.getQuantity() - qtyTracker[line.uuid];
                    line.update({ qty: newQty });
                }
                if (prepOrder) {
                    const prepLines = line.prep_line_ids;
                    let toTransfer = qtyTracker[line.uuid];
                    for (const prepLine of prepLines) {
                        const preparedQty = prepLine.quantity - prepLine.cancelled;
                        const transferredQty = Math.min(preparedQty, toTransfer);
                        if (transferredQty > 0) {
                            const newPrepLine = this.pos.models["pos.prep.line"].create({
                                prep_order_id: prepOrder,
                                pos_order_line_id: newLine,
                                product_id: prepLine.product_id.id,
                                quantity: transferredQty,
                                attribute_value_ids: prepLine.attribute_value_ids,
                            });
                            prepLinePairs.push([prepLine.uuid, newPrepLine.uuid]);
                            prepLine.quantity -= transferredQty;
                            toTransfer -= transferredQty;
                        }
                        if (toTransfer === 0) {
                            break;
                        }
                    }
                }
            }
        }

        this.linkSplitLines(newLines);
        for (const line of lineToDel) {
            line.delete();
        }
        await this.handleDiscountLines(originalOrder, newOrder);
        await this.handleServiceFeeLines(originalOrder, newOrder);
        originalOrder.setCustomerCount(originalOrder.getCustomerCount() - 1);
        return { newOrder, prepLinePairs };
    }

    setLineQtyStr(line) {
        const splitQty = this.qtyTracker[line.uuid];
        line.uiState.splitQty = `${splitQty} / ${line.getQuantityStr().unitPart}`;
    }

    refreshLinesQtyStr() {
        for (const line of this.orderlines) {
            if (line.uuid in this.qtyTracker) {
                this.setLineQtyStr(line);
            } else {
                line.uiState.splitQty = false;
            }
        }
    }

    back() {
        this.pos.navigate("ProductScreen", {
            orderUuid: this.pos.selectedOrderUuid,
        });
    }
}

registry.category("pos_pages").add("SplitBillScreen", {
    name: "SplitBillScreen",
    component: SplitBillScreen,
    route: `/pos/ui/${odoo.pos_config_id}/splitting/{string:orderUuid}`,
    params: {
        orderUuid: true,
        orderFinalized: false,
    },
});
