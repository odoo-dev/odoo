import { patch } from "@web/core/utils/patch";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";

patch(OrderPaymentValidation.prototype, {
    async isOrderValid(isForceValidate) {
        const isOrderValid = await super.isOrderValid(isForceValidate);
        const partner = this.order.getPartner();
        if (
            isOrderValid &&
            this.order.shipping_date &&
            !(partner.name && partner.street && partner.city && partner.country_id)
        ) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Incorrect address for shipping"),
                body: _t("The selected customer needs an address."),
            });
            return false;
        }
        if (isOrderValid) {
            return await this.checkLotsAvailability();
        }
        return isOrderValid;
    },

    async checkLotsAvailability() {
        const lotLines = this.order.lines.flatMap((line) =>
            line.pack_lot_ids
                .filter((packLot) => packLot.lot_name)
                .map((packLot) => [
                    line.product_id.id,
                    packLot.lot_name,
                    line.product_id.tracking === "serial" ? Math.sign(line.qty) : line.qty,
                ])
        );
        if (!lotLines.length || this.pos.data.network.offline) {
            return true;
        }
        let unavailableLots = [];
        try {
            unavailableLots = await this.pos.data.call("pos.order.line", "get_unavailable_lots", [
                this.pos.config.id,
                this.order.uuid,
                lotLines,
            ]);
        } catch {
            // Do not block the sale when the server cannot be reached, it is checked again at sync.
            return true;
        }
        if (unavailableLots.length) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Lot/Serial number already sold"),
                body: _t(
                    "The following lot/serial numbers have already been sold from another PoS order and are no longer available: %s. Please select other ones.",
                    unavailableLots.join(", ")
                ),
            });
            return false;
        }
        return true;
    },

    shouldAskForPartner() {
        return (
            super.shouldAskForPartner() || (this.order.shipping_date && !this.order.getPartner())
        );
    },

    async finalizeValidation() {
        const res = await super.finalizeValidation();
        try {
            // Print stock reports if needed.
            if (this.order.picking_type_id?.has_stock_reports_to_print) {
                const reports = await this.pos.data.call(
                    "pos.order",
                    "get_stock_reports_to_print",
                    [this.order.id]
                );
                for (const report of reports) {
                    await this.pos.action.doAction(report);
                }
            }
        } catch (error) {
            return this.handleValidationError(error);
        }
        return res;
    },
});
