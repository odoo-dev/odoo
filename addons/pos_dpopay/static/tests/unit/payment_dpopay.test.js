import { beforeEach, describe, expect, test, waitUntil } from "@odoo/hoot";
import { createPaymentLine, getFilledOrder, setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { onRpc } from "@web/../tests/web_test_helpers";
import { patch } from "@web/core/utils/patch";
import { PaymentDPOPay } from "@pos_dpopay/app/utils/payment/payment_dpopay";

definePosModels();

const APPROVED_RESULT = {
    success: true,
    complete: true,
    resultCode: "00",
    "Acquirer Name": "DPO PAY",
    authCode: "333777",
    panMasked: "4069 04** **** 2831",
    cardType: "VISA",
    rrn: "000000000040",
    TransactionDate: "21/10/2026",
    TransactionTime: "11:55",
};

let alerts = [];
let terminalCalls = [];

beforeEach(() => {
    alerts = [];
    terminalCalls = [];
    patch(PaymentDPOPay.prototype, {
        _showAlert(message) {
            alerts.push(message);
        },
    });
});

/**
 * Fake terminal: idle, accepts the transaction and tells whether the server polls it.
 * Status requests for the transaction itself are recorded so tests can check who polls.
 */
function mockTerminal({ backendPolling, statusResponse = { success: true, complete: false } }) {
    onRpc("pos.payment.method", "send_dpopay_request", ({ args }) => {
        const [, data, endpoint] = args;
        terminalCalls.push({ endpoint, data });
        if (endpoint === "get-status" && !data.sourceId) {
            return { success: true, displayText: "NO TXN / SYSTEM IDLE" };
        }
        if (endpoint === "start-transaction") {
            return { success: true, complete: false, ...(backendPolling && { backendPolling }) };
        }
        return statusResponse;
    });
}

async function setupDpo() {
    const store = await setupPosEnv();
    const order = await getFilledOrder(store);
    const paymentMethod = store.models["pos.payment.method"].find(
        (pm) => pm.payment_provider === "dpopay"
    );
    const dpo = paymentMethod.payment_interface;
    const { uuid } = createPaymentLine(store, order, paymentMethod, {
        amount: 10,
        payment_status: "waiting",
    });
    // Read the line the way the DPO interface does, so its updates are visible.
    const getLine = () => dpo.pos.models["pos.payment"].getBy("uuid", uuid);
    order.selectPaymentline(getLine());
    // The POS only polls the terminal itself while the payment screen is shown.
    store.navigate("PaymentScreen", { orderUuid: order.uuid });
    return { store, getLine, dpo };
}

function notifyBus(store, status) {
    const { method } = store.data.channels.find((c) => c.channel === "TERMINAL_TRANSACTION_STATUS");
    method(status);
}

// The POS waits for the server's status on the bus.
const isWaitingForServer = (dpo, line) =>
    Boolean(line.transaction_id && dpo.terminalTransactionWaiters[line.transaction_id]);

const statusPolls = () =>
    terminalCalls.filter(({ endpoint, data }) => endpoint === "get-status" && data.sourceId);

describe("server-side polling", () => {
    test("the bus reports the approval and the POS never polls the terminal", async () => {
        mockTerminal({ backendPolling: true });
        onRpc("pos.payment.method", "get_terminal_transaction_status", ({ args }) =>
            args[1].map((ref) => ({ transaction_ref: ref, state: "pending" }))
        );
        const { store, getLine, dpo } = await setupDpo();

        const result = dpo.sendPaymentRequest(getLine());
        await waitUntil(() => isWaitingForServer(dpo, getLine()));
        const start = terminalCalls.find(({ endpoint }) => endpoint === "start-transaction");
        expect(start.data.paymentUuid).toBe(getLine().uuid);
        expect(start.data.configId).toBe(store.config.id);

        notifyBus(store, {
            payment_method_id: getLine().payment_method_id.id,
            transaction_ref: getLine().transaction_id,
            payment_uuid: getLine().uuid,
            state: "success",
            message: "00 - Approved",
            result: APPROVED_RESULT,
        });

        expect(await result).toBe(true);
        expect(getLine().card_no).toBe("2831");
        expect(getLine().payment_method_authcode).toBe("333777");
        expect(statusPolls()).toHaveLength(0);
        expect(alerts).toEqual([]);
    });

    test("a status sent before the POS listened is fetched once", async () => {
        mockTerminal({ backendPolling: true });
        onRpc("pos.payment.method", "get_terminal_transaction_status", ({ args }) =>
            args[1].map((ref) => ({
                transaction_ref: ref,
                state: "success",
                result: APPROVED_RESULT,
            }))
        );
        const { getLine, dpo } = await setupDpo();

        expect(await dpo.sendPaymentRequest(getLine())).toBe(true);
        expect(getLine().card_no).toBe("2831");
        expect(statusPolls()).toHaveLength(0);
    });

    test("a declined payment shows the terminal message", async () => {
        mockTerminal({ backendPolling: true });
        onRpc("pos.payment.method", "get_terminal_transaction_status", () => []);
        const { store, getLine, dpo } = await setupDpo();

        const result = dpo.sendPaymentRequest(getLine());
        await waitUntil(() => isWaitingForServer(dpo, getLine()));
        notifyBus(store, {
            payment_method_id: getLine().payment_method_id.id,
            transaction_ref: getLine().transaction_id,
            payment_uuid: getLine().uuid,
            state: "failed",
            message: "05 - Do not honour",
            result: {},
        });

        expect(await result).toBe(false);
        expect(alerts).toEqual(["05 - Do not honour"]);
        expect(getLine().payment_status).toBe("retry");
    });

    test("statuses of other terminals are ignored", async () => {
        mockTerminal({ backendPolling: true });
        onRpc("pos.payment.method", "get_terminal_transaction_status", () => []);
        const { store, getLine, dpo } = await setupDpo();

        const result = dpo.sendPaymentRequest(getLine());
        await waitUntil(() => isWaitingForServer(dpo, getLine()));
        notifyBus(store, {
            payment_method_id: getLine().payment_method_id.id,
            transaction_ref: "ANOTHER-TILL",
            payment_uuid: "another-line",
            state: "success",
            result: APPROVED_RESULT,
        });
        notifyBus(store, {
            payment_method_id: getLine().payment_method_id.id,
            transaction_ref: getLine().transaction_id,
            payment_uuid: getLine().uuid,
            state: "cancelled",
            result: {},
        });

        expect(await result).toBe(false);
        expect(getLine().card_no).not.toBe("2831");
    });
});

test("without server-side polling the POS keeps polling the terminal", async () => {
    mockTerminal({
        backendPolling: false,
        statusResponse: { success: false, complete: true, declined: true },
    });
    const { getLine, dpo } = await setupDpo();

    expect(await dpo.sendPaymentRequest(getLine())).toBe(false);
    expect(statusPolls()).toHaveLength(1);
    expect(alerts).toEqual(["Payment is declined by DPO Pay."]);
});
