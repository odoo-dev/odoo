import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { fetchModelDefinitions, unmockedOrm } from "@web/../tests/_framework/module_set.hoot";
import { defineModels, onRpc } from "@web/../tests/web_test_helpers";
import { productModels } from "@product/../tests/product_test_helpers";
import { ProductReplenish } from "./mock_server/mock_models/product_replenish";
import { ReportStockQuantity } from "./mock_server/mock_models/report_stock_quantity";
import { StockLocation } from "./mock_server/mock_models/stock_location";
import { StockLot } from "./mock_server/mock_models/stock_lot";
import { StockMove } from "./mock_server/mock_models/stock_move";
import { StockMoveLine } from "./mock_server/mock_models/stock_move_line";
import { StockPackage } from "./mock_server/mock_models/stock_package";
import { StockPicking } from "./mock_server/mock_models/stock_picking";
import { StockPickingType } from "./mock_server/mock_models/stock_picking_type";
import { StockQuant } from "./mock_server/mock_models/stock_quant";
import { StockRoute } from "./mock_server/mock_models/stock_route";
import { StockWarehouse } from "./mock_server/mock_models/stock_warehouse";
import { UomUom } from "./mock_server/mock_models/uom_uom";

/**
 * Mock models for stock's Hoot tests, one file per model in
 * mock_server/mock_models/. They are `ServerModel`s: their fields are fetched
 * from the real server's model definitions (no field is written by hand), so a
 * field renamed or removed server-side breaks the tests using it. Only the
 * records, and the server methods a test relies on (with `onRpc`), are mocked:
 * no test ever reaches the real server's business logic.
 *
 * A fetched model keeps a relational field only if its comodel is a fetched
 * model too: every comodel the tested views use needs a `ServerModel`.
 */

const stockModels = {
    ProductReplenish,
    ReportStockQuantity,
    StockLocation,
    StockLot,
    StockMove,
    StockMoveLine,
    StockPackage,
    StockPicking,
    StockPickingType,
    StockQuant,
    StockRoute,
    StockWarehouse,
    UomUom,
};

export function defineStockModels() {
    defineMailModels();
    defineModels({ ...productModels, ...stockModels });
}

//-----------------------------------------------------------------------------
// Real views
//-----------------------------------------------------------------------------

/**
 * Registers the real `xmlid` view (eg. "stock.view_stock_move_operations") on
 * its mock model, so that a change to the view that breaks the client breaks
 * the tests too. Call it before mounting anything.
 *
 * The mock server can't process a view like the server does, so this:
 * - removes the nodes restricted to a group that isn't in `groups`;
 * - removes the fields the mock model doesn't have (relational fields whose
 *   comodel isn't mocked);
 * - adds, invisible, the fields the view mentions without showing them: its
 *   expressions (`invisible`, `context`...) read them.
 *
 * The user is in `groups` only, for the client code that checks them too.
 *
 * @param {typeof models.ServerModel} ModelClass
 * @param {string} xmlid
 * @param {{ groups?: string[] }} [options]
 */
export async function defineRealView(ModelClass, xmlid, { groups = [] } = {}) {
    const [, viewId] = await unmockedOrm(
        "ir.model.data",
        "check_object_reference",
        xmlid.split("."),
        {}
    );
    const arch = await unmockedOrm("ir.ui.view", "get_combined_arch", [[viewId]], {});
    const root = new DOMParser().parseFromString(arch, "text/xml").documentElement;
    const modelName = new ModelClass()._name;
    const { fields } = (await fetchModelDefinitions([modelName]))[modelName];

    for (const node of root.querySelectorAll("[groups]")) {
        if (!groups.includes(node.getAttribute("groups"))) {
            node.remove();
        }
    }

    for (const node of root.querySelectorAll("field")) {
        if (!(node.getAttribute("name") in fields)) {
            node.remove();
        }
    }

    const invisibleAttribute = root.tagName === "list" ? "column_invisible" : "invisible";
    const mentionedNames = new Set(root.outerHTML.match(/\w+/g));
    for (const name of Object.keys(fields)) {
        if (mentionedNames.has(name) && !root.querySelector(`field[name=${name}]`)) {
            const node = root.ownerDocument.createElement("field");
            node.setAttribute("name", name);
            node.setAttribute(invisibleAttribute, "1");
            node.setAttribute("readonly", "1");
            root.append(node);
        }
    }

    onRpc("res.users", "has_group", ({ args }) => groups.includes(args[1]));
    ModelClass._views = {
        ...ModelClass._views,
        [`${root.tagName},${xmlid}`]: root.outerHTML,
    };
}
