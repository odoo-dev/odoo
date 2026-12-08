import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { expect, test } from "@odoo/hoot";
import { queryAllTexts } from "@odoo/hoot-dom";
import { freezeTime, runAllTimers } from "@odoo/hoot-mock";
import {
    clickSave,
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
} from "@web/../tests/web_test_helpers";

class SaleOrder extends models.Model {
    _name = "sale.order";

    name = fields.Char();

    _records = [
        { id: 1, name: "S00012" },
        { id: 2, name: "S00013" },
    ];
}

class PurchaseOrder extends models.Model {
    _name = "purchase.order";

    name = fields.Char();

    _records = [{ id: 1, name: "P00012" }];
}

class StockPicking extends models.Model {
    _name = "stock.picking";

    origin = fields.Char();
    sale_id = fields.Many2one({ relation: "sale.order", string: "Sales Order" });
    purchase_id = fields.Many2one({ relation: "purchase.order", string: "Purchase Order" });

    _records = [{ id: 1, origin: "S00012", sale_id: 1 }];
}

defineModels([SaleOrder, PurchaseOrder, StockPicking]);
defineMailModels();

const arch = `
    <form>
        <field name="origin" widget="stock_source_document" document_fields="sale_id,purchase_id" placeholder="e.g. PO0032"/>
        <field name="sale_id" invisible="1"/>
        <field name="purchase_id" invisible="1"/>
    </form>`;

test("source document field: link, remove, suggestions and free text", async () => {
    onRpc("web_save", ({ args }) => {
        expect.step(args[1]);
    });
    await mountView({ type: "form", resModel: "stock.picking", resId: 1, arch });

    // the link names the source document: neither its name as text nor a placeholder next to it
    expect("a.o_stock_source_document").toHaveText("S00012");
    expect(".o_stock_source_document_field input").toHaveValue("");
    expect(".o_stock_source_document_field input").toHaveAttribute("placeholder", "");

    // removing the document saves the record, and shows the free text again
    await contains(".o_stock_source_document_remove").click();
    expect.verifySteps([{ sale_id: false }]);
    expect(".o_stock_source_document").toHaveCount(0);
    expect(".o_stock_source_document_field input").toHaveValue("S00012");
    expect(".o_stock_source_document_field input").toHaveAttribute("placeholder", "e.g. PO0032");

    // the suggestions are grouped by kind of document; picking one sets it and saves the
    // record, the free text is kept
    freezeTime();
    await contains(".o_stock_source_document_field input").edit("00012", { confirm: false });
    await runAllTimers();
    expect(queryAllTexts(".o-autocomplete.dropdown li")).toEqual([
        "Sales Order",
        "S00012",
        "Purchase Order",
        "P00012",
    ]);
    await contains(".dropdown .dropdown-item:contains(P00012)").click();
    expect.verifySteps([{ purchase_id: 1 }]);
    expect("a.o_stock_source_document").toHaveText("P00012");
    expect(".o_stock_source_document_field input").toHaveValue("S00012");

    // what matches no document is free text
    await contains(".o_stock_source_document_field input").edit("Phone call");
    await runAllTimers();
    await clickSave();
    expect.verifySteps([{ origin: "Phone call" }]);
    expect("a.o_stock_source_document").toHaveText("P00012");
    expect(".o_stock_source_document_field input").toHaveValue("Phone call");
});
