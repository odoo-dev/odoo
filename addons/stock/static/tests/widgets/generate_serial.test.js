import { describe, expect, test, waitFor, waitForNone } from "@odoo/hoot";
import {
    contains,
    MockServer,
    mountViewInDialog,
    onRpc,
} from "@web/../tests/web_test_helpers";
import { StockMove } from "../mock_server/mock_models/stock_move";
import { StockMoveLine } from "../mock_server/mock_models/stock_move_line";
import {
    createMove,
    defineStockCommon,
    productLot,
    productSerial,
    stockLocation,
    supplierLocation,
} from "../common";
import { defineRealView } from "../helpers";

/**
 * The "Generate Serials"/"Generate Lot numbers" widget
 * (addons/stock/static/src/widgets/generate_serial.js), in the move's real
 * "Details" dialog (`stock.view_stock_move_operations`).
 */

// Desktop flows: on mobile, these views render differently (eg. kanban x2many).
describe.current.tags("desktop");
defineStockCommon();

const LOT_GROUPS = ["stock.group_production_lot"];

/**
 * Mocks `action_generate_lot_line_vals`, which turns the dialog's inputs into
 * move line values: steps what the dialog sent, and answers the given lot
 * names and quantities. How the server names and splits the lots isn't this
 * widget's business (see the Python tests).
 */
function mockGenerateLotLineVals(product, ...answers) {
    onRpc("stock.move", "action_generate_lot_line_vals", ({ args }) => {
        const [contextData, mode, firstLot, count] = args;
        expect.step(`generate ${mode} ${firstLot} ${count} ${contextData.default_quantity}`);
        const lots = answers.shift();
        return lots.map(([lotName, quantity]) => ({
            lot_name: lotName,
            quantity,
            product_id: { id: product.id, display_name: product.name },
            location_dest_id: { id: stockLocation.id, display_name: stockLocation.name },
        }));
    });
}

function getMoveLines() {
    return MockServer.env["stock.move.line"]
        .search_read([["move_id", "=", 1]], ["lot_name", "quantity"])
        .map((line) => [line.lot_name, line.quantity])
        .sort();
}

test("generating serial numbers", async () => {
    const move = createMove(productSerial, supplierLocation, stockLocation, {
        product_uom_qty: 5,
        product_qty: 5,
        quantity: 5,
        state: "assigned",
        display_assign_serial: true,
        show_lots_text: true,
    });
    await defineRealView(StockMove, "stock.view_stock_move_operations", { groups: LOT_GROUPS });
    await defineRealView(StockMoveLine, "stock.view_stock_move_line_operation_tree", {
        groups: LOT_GROUPS,
    });
    mockGenerateLotLineVals(productSerial, [
        ["sn_1", 1],
        ["sn_2", 1],
        ["sn_3", 1],
    ]);
    await mountViewInDialog({ type: "form", resModel: "stock.move", resId: move.id });

    await contains(".o_widget_generate_serials button").click();
    await waitFor(".modal:contains(Generate Serial numbers)");
    // Defaults to the move's demand.
    expect(".modal div[name=next_serial_count] input").toHaveValue(5);
    await contains(".modal div[name=next_serial] input").edit("sn_1");
    await contains(".modal div[name=next_serial_count] input").edit("3");
    await contains(".modal .btn-primary:contains(Validate)").click();

    await waitForNone(".modal:contains(Generate Serial numbers)");
    // Serials: a count of serials, over the move's whole quantity.
    expect.verifySteps(["generate generate sn_1 3 5"]);
    expect(".o_field_cell[name=lot_name]").toHaveCount(3);
    await contains(".o_form_button_save").click();

    expect(getMoveLines()).toEqual([
        ["sn_1", 1],
        ["sn_2", 1],
        ["sn_3", 1],
    ]);
});

test("generating lot numbers, replacing then keeping lines", async () => {
    const move = createMove(productLot, supplierLocation, stockLocation, {
        product_uom_qty: 100,
        product_qty: 100,
        quantity: 100,
        move_line_ids: [1],
        state: "assigned",
        display_assign_serial: true,
        show_lots_text: true,
    });
    StockMoveLine._records = [
        {
            id: 1,
            move_id: move.id,
            product_id: productLot.id,
            location_id: supplierLocation.id,
            location_dest_id: stockLocation.id,
            lot_name: "old_lot",
            quantity: 100,
        },
    ];
    await defineRealView(StockMove, "stock.view_stock_move_operations", { groups: LOT_GROUPS });
    await defineRealView(StockMoveLine, "stock.view_stock_move_line_operation_tree", {
        groups: LOT_GROUPS,
    });
    mockGenerateLotLineVals(
        productLot,
        [
            ["lot_1_1", 30],
            ["lot_1_2", 20],
        ],
        [
            ["lot_2_1", 40],
            ["lot_2_2", 10],
        ]
    );
    await mountViewInDialog({ type: "form", resModel: "stock.move", resId: move.id });
    expect(".o_field_cell[name=lot_name]").toHaveCount(1);

    // First batch, "keep lines" unchecked: replaces the existing line. The
    // quantity per lot is a decimal: set with a direct `.value` write + events
    // rather than typed keys, as a native <input type="number"> doesn't accept
    // a typed "." the same way across browsers.
    await contains(".o_widget_generate_serials button").click();
    await waitFor(".modal:contains(Generate Lot numbers)");
    // Defaults to the move's quantity.
    expect(".modal div[name=total_received] input").toHaveValue(100);
    await contains(".modal div[name=next_serial] input").edit("lot_1_1");
    const countInput = await waitFor(".modal div[name=next_serial_count] input");
    countInput.value = "30.5";
    countInput.dispatchEvent(new Event("input"));
    countInput.dispatchEvent(new Event("change"));
    await contains(".modal div[name=total_received] input").edit("50");
    await contains(".modal .modal-footer button.btn-primary:contains(Validate)").click();

    await waitForNone(".modal:contains(Generate Lot numbers)");
    // Lots: a quantity per lot (not rounded), over the total received.
    expect.verifySteps(["generate generate lot_1_1 30.5 50"]);
    expect(".o_field_cell[name=lot_name]").toHaveCount(2);
    expect(".o_field_cell[name=lot_name]:contains(old_lot)").toHaveCount(0);

    // Second batch, "keep lines" checked: added to the first batch's lines.
    await contains(".o_widget_generate_serials button").click();
    await waitFor(".modal:contains(Generate Lot numbers)");
    await contains(".modal div[name=next_serial] input").edit("lot_2_1");
    await contains(".modal div[name=next_serial_count] input").edit("40");
    await contains(".modal div[name=total_received] input").edit("50");
    await contains(".modal div[name=keep_lines] input").click();
    await contains(".modal .modal-footer button.btn-primary:contains(Validate)").click();

    await waitForNone(".modal:contains(Generate Lot numbers)");
    expect.verifySteps(["generate generate lot_2_1 40 50"]);
    expect(".o_field_cell[name=lot_name]").toHaveCount(4);
    await contains(".o_form_button_save").click();

    expect(getMoveLines()).toEqual([
        ["lot_1_1", 30],
        ["lot_1_2", 20],
        ["lot_2_1", 40],
        ["lot_2_2", 10],
    ]);
});
