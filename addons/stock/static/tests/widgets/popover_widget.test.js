import { expect, test } from "@odoo/hoot";
import { contains, mountView } from "@web/../tests/web_test_helpers";
import { StockPackage } from "../mock_server/mock_models/stock_package";
import { defineStockModels } from "../helpers";

/**
 * The `popover_widget`: an icon showing a popover, both described by the
 * field's JSON. Used on `stock.package.json_popover`, whose JSON below is the
 * one the server computes for a package with several destinations.
 */

defineStockModels();

test("showing the popover described by the field's JSON", async () => {
    StockPackage._records = [
        {
            id: 1,
            name: "PACK001",
            json_popover: JSON.stringify({
                title: "Multiple destinations",
                msg: "This package is currently set to be sent in WH/Stock/Shelf 1, WH/Stock/Shelf 2.",
                color: "text-warning",
                icon: "warning",
            }),
        },
        // No `icon`/`color`: the widget's defaults.
        { id: 2, name: "PACK002", json_popover: JSON.stringify({ msg: "Just a note." }) },
    ];
    await mountView({
        type: "list",
        resModel: "stock.package",
        arch: `
            <list>
                <field name="name"/>
                <field name="json_popover" widget="popover_widget"/>
            </list>`,
    });

    expect(".o_data_row:eq(0) button[data-icon=warning].text-warning").toHaveCount(1);
    expect(".o_data_row:eq(1) button[data-icon=info].text-primary").toHaveCount(1);
    expect(".popover").toHaveCount(0);

    await contains(".o_data_row:eq(0) button[data-icon=warning]").click();
    expect(".popover").toHaveText(
        "Multiple destinations\nThis package is currently set to be sent in WH/Stock/Shelf 1, WH/Stock/Shelf 2."
    );
});
