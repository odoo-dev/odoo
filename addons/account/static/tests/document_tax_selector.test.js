import { expect, test } from "@odoo/hoot";
import { queryAllTexts, queryOne, waitFor } from "@odoo/hoot-dom";
import {
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
} from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";

class AccountTax extends models.Model {
    _name = "account.tax";

    name = fields.Char();

    _records = [
        { id: 10, name: "TCS 1%" },
        { id: 11, name: "TCS 2%" },
        { id: 12, name: "GST 18%" },
    ];
}

class Document extends models.Model {
    name = fields.Char();
    document_tax_domain = fields.Json();
    document_tax_id = fields.Many2one({ relation: "account.tax" });

    _records = [
        { id: 1, name: "With document taxes", document_tax_domain: [["id", "in", [10, 11]]], document_tax_id: 10 },
        { id: 2, name: "Without document taxes", document_tax_domain: false },
    ];
    _views = {
        form: `
            <form>
                <widget name="document_tax_selector" invisible="not document_tax_domain"/>
                <field name="name"/>
            </form>
        `,
    };
}

defineModels([AccountTax, Document]);
defineMailModels();

test.tags("desktop");
test("apply and remove a document-wide tax", async () => {
    onRpc("document", "apply_document_tax", ({ args }) => {
        expect.step(`apply ${args[0]} ${args[1]}`);
        return true;
    });
    await mountView({ type: "form", resModel: "document", resId: 1 });
    expect(".o_document_tax_selector_tag").toHaveText("TCS 1%");
    expect(".o_document_tax_selector_input").toHaveClass("d-none");

    await contains(".o_document_tax_selector_tag").click();
    expect(".o_document_tax_selector_tag").toHaveCount(0);
    expect(".o_document_tax_selector_input input").toBeFocused();
    await waitFor(".o-autocomplete--dropdown-item");
    expect(queryAllTexts(".o-autocomplete--dropdown-item")).toEqual([
        "TCS 1%",
        "TCS 2%",
        "Search more...",
    ]);

    // A real click on an option blurs the input before selecting it.
    queryOne(".o_document_tax_selector_input input").blur();
    await contains(".o-autocomplete--dropdown-item:contains('TCS 2%')").click();
    expect.verifySteps(["apply 1 11"]);
    expect(".o_document_tax_selector_tag").toHaveCount(1);

    await contains(".o_document_tax_selector_remove").click();
    expect.verifySteps(["apply 1 false"]);
});

test.tags("desktop");
test("leaving the input shows the badge again", async () => {
    onRpc("document", "apply_document_tax", () => {
        expect.step("apply");
    });
    await mountView({ type: "form", resModel: "document", resId: 1 });
    await contains(".o_document_tax_selector_tag").click();
    await contains(".o_field_widget[name=name] input").click();
    expect(".o_document_tax_selector_tag").toHaveText("TCS 1%");
    expect.verifySteps([]);
});

test("hidden without document taxes", async () => {
    await mountView({ type: "form", resModel: "document", resId: 2 });
    expect(".o_document_tax_selector").toHaveCount(0);
});
