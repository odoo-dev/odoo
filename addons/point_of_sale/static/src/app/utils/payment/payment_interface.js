/**
 * Implement this interface to support a new payment method in the POS:
 *
 * import { PaymentInterface } from "@point_of_sale/app/utils/payment/payment_interface";
 * class MyPayment extends PaymentInterface {}
 *
 * To connect the interface to the right payment methods register it:
 *
 * import { registry } models from "@web/core/registry";
 * registry.category("pos_payment_providers").add("my_payment", MyPayment);
 *
 * my_payment is the technical name of the added selection in payment_provider
 *
 * If necessary new fields can be loaded on any model:
 * by overriding the loader_params of the models in the back end
 * in the `pos.session` model
 */
const TERMINAL_TRANSACTION_CHANNEL = "TERMINAL_TRANSACTION_STATUS";
// Safety net when the bus stays silent; the server answers from its own polling.
const TERMINAL_STATUS_CHECK_MS = 30 * 1000;

export class PaymentInterface {
    constructor(pos, payment_method_id) {
        this.setup(pos, payment_method_id);
    }

    setup(pos, payment_method_id) {
        this.env = pos.env;
        this.pos = pos;
        this.notification = pos.notification;
        this.orm = pos.data.orm;
        this.dialog = pos.dialog;
        this.payment_method_id = payment_method_id;
        this.supports_refunds = true;
        this.terminalTransactionWaiters = {};
        this.terminalTransactionStatuses = {};
    }

    // ----- Server-side polling (see `pos.payment.method._track_terminal_transaction`) -----

    /**
     * Wait until the server reports a final status for a transaction it polls. The status comes
     * from the bus; after a reconnection, and every 30 seconds as a safety net, it is fetched.
     *
     * @param {string} transactionRef - The provider reference given to `_track_terminal_transaction`
     * @returns {Promise<{state: string, message: string, result: Object}>} the final status, where
     * `state` is `success`, `failed`, `cancelled` or `timeout`
     */
    waitForTerminalTransaction(transactionRef) {
        this._listenToTerminalTransactions();
        const known = this.terminalTransactionStatuses[transactionRef];
        if (known) {
            delete this.terminalTransactionStatuses[transactionRef];
            return Promise.resolve(known);
        }
        return new Promise((resolve) => {
            const check = () => this.fetchTerminalTransactionStatus([transactionRef]);
            const intervalId = setInterval(check, TERMINAL_STATUS_CHECK_MS);
            const bus = this.pos.data.bus;
            bus.addEventListener("BUS:CONNECT", check);
            this.terminalTransactionWaiters[transactionRef] = (status) => {
                clearInterval(intervalId);
                bus.removeEventListener("BUS:CONNECT", check);
                resolve(status);
            };
            // The final status may have been sent before we started listening.
            check();
        });
    }

    /**
     * Whether the server polls this transaction; false if it is unknown to the server.
     * Used after a reload to resume a payment the right way.
     */
    async isTerminalTransactionTracked(transactionRef) {
        const statuses = await this.fetchTerminalTransactionStatus([transactionRef]);
        return Boolean(statuses?.length);
    }

    async fetchTerminalTransactionStatus(transactionRefs) {
        try {
            const statuses = await this.callPaymentMethod("get_terminal_transaction_status", [
                [this.payment_method_id.id],
                transactionRefs,
            ]);
            statuses.forEach((status) => this.onTerminalTransactionStatus(status));
            return statuses;
        } catch {
            // Offline: the status is fetched again on reconnection.
            return null;
        }
    }

    onTerminalTransactionStatus(status) {
        if (status.state === "pending") {
            return;
        }
        const waiter = this.terminalTransactionWaiters[status.transaction_ref];
        if (waiter) {
            delete this.terminalTransactionWaiters[status.transaction_ref];
            waiter(status);
        } else if (this.pos.models["pos.payment"].getBy("uuid", status.payment_uuid)) {
            // Arrived before `waitForTerminalTransaction` was called for one of our lines.
            this.terminalTransactionStatuses[status.transaction_ref] = status;
        }
    }

    _listenToTerminalTransactions() {
        // One subscription for every terminal: route each status to its payment method.
        this.connectWebSocket(TERMINAL_TRANSACTION_CHANNEL, (status) => {
            const paymentMethod = this.pos.models["pos.payment.method"].get(
                status.payment_method_id
            );
            paymentMethod?.payment_interface?.onTerminalTransactionStatus(status);
        });
    }

    /**
     * This getter is used for cash machines to display the amount
     * of money that has been inserted in real time. If a number is
     * returned, it will be shown as a formatted currency in the
     * payment line display.
     *
     * @returns {number | null}
     */
    get amountInserted() {
        return null;
    }

    /**
     * Called when a user clicks the "Send" button in the
     * interface. This should initiate a payment request and return a
     * Promise that resolves when the final status of the payment line
     * is set with setPaymentStatus.
     *
     * For successful transactions setReceiptInfo() should be used
     * to set info that should to be printed on the receipt. You
     * should also set card_type and transaction_id on the line for
     * successful transactions.
     *
     * @param {Object} line - The payment line object
     * @returns {Promise} resolved with a boolean that is false when
     * the payment should be retried. Rejected when the status of the
     * paymentline will be manually updated.
     */
    async sendPaymentRequest(line) {}

    /**
     * Called when a user removes a payment line that's still waiting
     * on send_payment_request to complete. Should execute some
     * request to ensure the current payment request is
     * cancelled. This is not to refund payments, only to cancel
     * them. The payment line being cancelled will be deleted
     * automatically after the returned promise resolves.
     *
     * @param {Object} line - The payment line object
     * @returns {Promise}
     */
    async sendPaymentCancel(line) {}

    onForceDone() {}

    /**
     * Called when the payment screen in the POS is closed (by
     * e.g. clicking the "Back" button). Could be used to cancel in
     * progress payments.
     */
    close() {}

    /**
     * This method is a helper for the payment terminal to
     * subscribe to its corresponding bus messages in the backend,
     * enabling webhook payment confirmations.
     *
     * @param {string} channel - The message channel to subscribe to
     * @param {(message) => void} callback - The callback to run
     */
    connectWebSocket(channel, callback) {
        if (!this.pos.data.channels.some((channelInfo) => channelInfo.channel === channel)) {
            this.pos.data.connectWebSocket(channel, callback);
        }
    }

    /**
     * This wraps calls to actions on the `pos.payment.method` model.
     * It should always be used instead of calling the ORM directly, so
     * that it can be overridden in e.g. `pos_self_order`.
     *
     * @param {string} method - The action to call on `pos.payment.method`
     * @param {any[]} args - The action args to send
     * @param {Record<string, any>} [kwargs] - The action kwargs to send
     */
    async callPaymentMethod(method, args, kwargs = {}) {
        return await this.env.services.orm.silent.call("pos.payment.method", method, args, kwargs);
    }

    /**
     * Return true if the amount that was authorized can be modified,
     * false otherwise
     * @param {string} uuid - The id of the paymentline
     */
    canBeAdjusted(uuid) {
        return false;
    }

    /**
     * Called when the amount authorized by a payment request should
     * be adjusted to account for a new order line, it can only be called if
     * canBeAdjusted returns True
     * @param {string} uuid - The id of the paymentline
     */
    sendPaymentAdjust(uuid) {}
}
