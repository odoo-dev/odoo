import { describe, expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains, getService, mountWebClient, onRpc } from "@web/../tests/web_test_helpers";
import { ProductReplenish } from "../mock_server/mock_models/product_replenish";
import { defineStockCommon, product } from "../common";
import { defineRealView } from "../helpers";

/**
 * The forecasted report (`stock_forecasted` client action).
 */

defineStockCommon();

/**
 * Opens the forecast of `product`, with the given report lines, and
 * steps each (re)load.
 */
async function openForecast(lines = []) {
    await defineRealView(ProductReplenish, "stock.view_product_replenish");

    // The page reads the warehouses each time it (re)loads.
    onRpc("stock.warehouse", "search_read", () => {
        expect.step("load report");
    });
    onRpc("stock.forecasted_product_template", "get_report_values", () => ({
        docs: {
            product_templates: [{ id: product.product_tmpl_id, display_name: product.name }],
            product_templates_ids: [product.product_tmpl_id],
            product_variants: [{ id: product.id, combination_name: "" }],
            product_variants_ids: [product.id],
            multiple_product: false,
            product: {
                [product.id]: {
                    quantity_on_hand: 0,
                    incoming_qty: 0,
                    outgoing_qty: 0,
                    virtual_available: 0,
                    free_qty: 0,
                    qty: { in: 0, out: 0 },
                    draft_picking_qty: { in: 0, out: 0 },
                    uom: "Units",
                    leadtime: { total_delay: 0, details: {} },
                },
            },
            lines,
            user_can_edit_pickings: true,
        },
        precision: 2,
    }));

    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "stock_forecasted",
        name: "Forecasted Report",
        context: { active_id: product.product_tmpl_id, active_model: "product.template" },
    });
    expect.verifySteps(["load report"]);
}

//-----------------------------------------------------------------------------
// Details
//-----------------------------------------------------------------------------

/**
 * A line as the server's `_prepare_report_line` builds it: `quantity` units of
 * the WH/IN/00001 receipt, expected on `receiptDate`, used by a delivery.
 */
function makeReceiptLine(id, quantity, receiptDate) {
    return {
        document_in: { _name: "stock.picking", id: 10, name: "WH/IN/00001" },
        document_out: { _name: "stock.picking", id: 20 + id, name: `WH/OUT/0000${id}` },
        receipt_date: receiptDate,
        delivery_date: "01/10/2024",
        product: { id: product.id, display_name: product.name },
        replenishment_filled: true,
        is_late: false,
        delivery_late: false,
        receipt_late: false,
        quantity,
        move_in: { id: 100, move_orig_ids: [] },
        move_out: { id: 200 + id, move_orig_ids: [], picking_id: { id: 20 + id, priority: "0" } },
        reservation: false,
        in_transit: false,
        is_matched: false,
        uom_id: { id: 1, display_name: "Units" },
    };
}

const RECEIPT_CELL = ".o_forecasted_details_table td:contains(WH/IN/00001)";

test("lines of a receipt expected on the same date share one cell with their total", async () => {
    await openForecast([makeReceiptLine(1, 3, "01/01/2024"), makeReceiptLine(2, 5, "01/01/2024")]);

    expect(".o_forecasted_details_table td[name=usedby_cell]").toHaveCount(2);
    expect(RECEIPT_CELL).toHaveCount(1);
    expect(RECEIPT_CELL).toHaveAttribute("rowspan", "2");
    expect(RECEIPT_CELL).toHaveText(/8\.00 Units expected on 01\/01\/2024/);
});

test("lines of a receipt expected on different dates keep their own cell", async () => {
    await openForecast([makeReceiptLine(1, 3, "01/01/2024"), makeReceiptLine(2, 5, "01/03/2024")]);

    expect(RECEIPT_CELL).toHaveCount(2);
    expect(`${RECEIPT_CELL}:eq(0)`).toHaveText(/3\.00 Units expected on 01\/01\/2024/);
    expect(`${RECEIPT_CELL}:eq(1)`).toHaveText(/5\.00 Units expected on 01\/03\/2024/);
});

//-----------------------------------------------------------------------------
// Replenish button
//-----------------------------------------------------------------------------

describe("Replenish button", () => {
    // Opens a form dialog through the web client: desktop flow.
    describe.current.tags("desktop");

    /**
     * The forecast report's "Replenish" button opens the `product.replenish`
     * wizard in a dialog.
     *
     * What this checks: closing that dialog, discarded or processed, doesn't
     * reload the report in a loop. Reloading the report closes every dialog with
     * `noReload`, which calls the dialog's `onClose` again: without
     * ForecastedButtons._onClose's `noReload` guard, it never ends.
     */

    test("discarding the Replenish dialog closes it without reloading the report", async () => {
        await openForecast();

        await contains(".o_forecasted_replenish_btn").click();
        expect(".modal .o_form_view").toHaveCount(1);
        await contains(".modal .btn-close").click();
        await animationFrame();

        expect(".modal").toHaveCount(0);
        expect.verifySteps([]);
    });

    test("processing the Replenish dialog closes it without reloading the report", async () => {
        onRpc("product.replenish", "launch_replenishment", () => {
            expect.step("launch_replenishment");
            // Same shape as the server's answer when it created an order.
            return {
                type: "ir.actions.client",
                tag: "display_notification",
                params: {
                    title: "The following replenishment order has been generated",
                    message: "%s",
                    links: [{ label: "WH/INT/00001", url: "#" }],
                    sticky: false,
                    next: { type: "ir.actions.act_window_close", infos: { done: true } },
                },
            };
        });
        await openForecast();

        await contains(".o_forecasted_replenish_btn").click();
        await contains(".modal button[name=launch_replenishment]").click();
        await animationFrame();

        expect(".modal").toHaveCount(0);
        expect.verifySteps(["launch_replenishment"]);
    });
});
