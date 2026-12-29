import { beforeEach, expect, test } from "@odoo/hoot";
import { mountView } from "@web/../tests/web_test_helpers";
import { StockPickingType } from "../mock_server/mock_models/stock_picking_type";
import { defineStockModels } from "../helpers";

import "@stock/components/stock_overview/stock_overview";

const sampleGraph = JSON.stringify([
    {
        key: "Sample",
        values: [{ value: 0, type: "sample", label: "before" }],
    },
]);
const realGraph = JSON.stringify([
    {
        key: "Real",
        values: [{ value: 3, type: "present", label: "today" }],
    },
]);

/**
 * The operation types dashboard (`stock_dashboard_kanban` js_class) and its
 * graphs (`picking_type_dashboard_graph`).
 */

defineStockModels();

beforeEach(() => {
    StockPickingType._records = [
        { id: 1, name: "Receipts", code: "incoming", kanban_dashboard_graph: sampleGraph },
        { id: 2, name: "Delivery Orders", code: "outgoing", kanban_dashboard_graph: sampleGraph },
    ];
});

const cardTemplate = (fieldXml) => /* xml */ `
    <kanban js_class="stock_dashboard_kanban">
        <templates>
            <t t-name="card">
                <field name="name"/>
                ${fieldXml}
            </t>
        </templates>
    </kanban>`;

test("does not crash when kanban_dashboard_graph is not in the arch (e.g. removed via Studio)", async () => {
    await mountView({
        type: "kanban",
        resModel: "stock.picking.type",
        arch: cardTemplate(""),
    });

    expect(".o_kanban_record:not(.o_kanban_ghost)").toHaveCount(2);
});

test("still renders when all kanban_dashboard_graph data is sample", async () => {
    await mountView({
        type: "kanban",
        resModel: "stock.picking.type",
        arch: cardTemplate(
            `<field name="kanban_dashboard_graph" graph_type="bar" widget="picking_type_dashboard_graph"/>`
        ),
    });

    expect(".o_kanban_record:not(.o_kanban_ghost)").toHaveCount(2);
    expect(".o_dashboard_graph canvas").toHaveCount(2);
});

test("still renders when kanban_dashboard_graph data is a mix of sample and real records", async () => {
    StockPickingType._records[1].kanban_dashboard_graph = realGraph;

    await mountView({
        type: "kanban",
        resModel: "stock.picking.type",
        arch: cardTemplate(
            `<field name="kanban_dashboard_graph" graph_type="bar" widget="picking_type_dashboard_graph"/>`
        ),
    });

    expect(".o_kanban_record:not(.o_kanban_ghost)").toHaveCount(2);
    expect(".o_dashboard_graph canvas").toHaveCount(2);
});
