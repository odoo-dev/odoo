import { expect, test } from "@odoo/hoot";
import { contains, getService, mountWebClient, onRpc } from "@web/../tests/web_test_helpers";
import { defineStockModels } from "../helpers";

/**
 * The traceability report (`stock_report_generic` client action). The server
 * gives the lines, level by level; the client folds and unfolds them, fetching
 * a line's children only the first time it's unfolded.
 */

defineStockModels();

/** A line as the server's `_make_dict_move` builds it. */
function makeLine(id, reference, values = {}) {
    return {
        id,
        model_name: "stock.move.line",
        record_id: id,
        line_type: "parent",
        level: 1,
        unfoldable: false,
        reference,
        res_model: "stock.picking",
        res_id: id,
        columns: [
            { name: "reference", value: reference },
            { name: "product", value: "Product Lot" },
            { name: "date", value: "01/01/2026" },
            { name: "lot_name", value: "LOT001" },
            { name: "source_name", value: "WH/Stock" },
            { name: "destination_name", value: "Customers" },
            { name: "quantity", value: "5.00 Units" },
        ],
        ...values,
    };
}

test("unfolding a line fetches its children once", async () => {
    onRpc("stock.traceability.report", "get_main_lines", () => [
        makeLine(1, "WH/OUT/00001", { unfoldable: true }),
    ]);
    onRpc("stock.traceability.report", "get_lines", ({ args, kwargs }) => {
        expect.step(`get_lines ${args[0]} ${kwargs.model_name} ${kwargs.record_id} ${kwargs.level}`);
        return [makeLine(2, "WH/IN/00001", { level: 31 })];
    });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.client",
        tag: "stock_report_generic",
        context: { active_id: 1, model: "stock.lot" },
    });
    expect(".o_stock_reports_table tbody tr").toHaveCount(1);
    expect("button:contains(Unfold)").toHaveCount(1);

    await contains(".o_stock_reports_caret_icon").click();
    expect.verifySteps(["get_lines parent stock.move.line 1 31"]);
    expect(".o_stock_reports_table tbody tr").toHaveCount(2);
    expect(".o_stock_reports_table tbody tr:eq(1)").toHaveText(/WH\/IN\/00001/);
    expect("button:contains(Fold)").toHaveCount(1);

    // Folding and unfolding again reuses the children already fetched.
    await contains(".o_stock_reports_caret_icon").click();
    expect(".o_stock_reports_table tbody tr").toHaveCount(1);
    await contains(".o_stock_reports_caret_icon").click();
    expect(".o_stock_reports_table tbody tr").toHaveCount(2);
    expect.verifySteps([]);
});
