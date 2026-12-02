import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { expect, test } from "@odoo/hoot";
import { defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";

class Product extends models.Model {
    _name = "product.product";
    name = fields.Char();
    _records = [
        { id: 1, name: "Blue Chair" },
        { id: 2, name: "Desk lamp" },
        { id: 3, name: "Plain Table" },
        { id: 4, name: "Sofa" },
    ];
}

class StockMove extends models.Model {
    _name = "stock.move";
    product_id = fields.Many2one({ relation: "product.product" });
    description_picking = fields.Text();
    product_display_name_lang = fields.Char();
    _records = [
        // customer in another language: description is the translated name
        { id: 1, product_id: 1, description_picking: "Chaise Bleue", product_display_name_lang: "Chaise Bleue" },
        // slightly different translation
        { id: 2, product_id: 2, description_picking: "Desk lamp.", product_display_name_lang: "Desk lamp." },
        // same language / missing translation
        { id: 3, product_id: 3, description_picking: "Plain Table", product_display_name_lang: "Plain Table" },
        // a real description must stay visible
        { id: 4, product_id: 4, description_picking: "Fragile", product_display_name_lang: "Canapé" },
    ];
}

defineModels([Product, StockMove]);
defineMailModels();

test("description equal to the product name in the document language is hidden", async () => {
    await mountView({
        type: "list",
        resModel: "stock.move",
        arch: `<list>
                <field name="product_display_name_lang" column_invisible="True"/>
                <field name="product_id"/>
                <field name="description_picking" widget="description_picking_text"/>
            </list>`,
    });
    expect(".o_data_row td[name=description_picking]").toHaveCount(4);
    expect(".o_data_row:eq(0) td[name=description_picking]").toHaveText("");
    expect(".o_data_row:eq(1) td[name=description_picking]").toHaveText("");
    expect(".o_data_row:eq(2) td[name=description_picking]").toHaveText("");
    expect(".o_data_row:eq(3) td[name=description_picking]").toHaveText("Fragile");
});
