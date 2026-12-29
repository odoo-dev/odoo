import { describe, expect, test, waitForNone } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains, MockServer, mountView, onRpc } from "@web/../tests/web_test_helpers";
import {
    createLocation,
    createProduct,
    createQuant,
    defineStockCommon,
    product,
    stockLocation,
} from "../common";

/**
 * The inventory list: the `inventory_report_list` js_class and its "Counted
 * Quantity" column (`counted_quantity_widget`).
 */

defineStockCommon();

/** Fills a many2one of the row being edited, from its dropdown. */
async function selectMany2one(fieldName, name) {
    await contains(`.o_selected_row [name=${fieldName}] input`).edit(name, { confirm: false });
    await contains(`.o-autocomplete--dropdown-item:contains("${name}")`).click();
}

/** Doesn't press Enter: in an editable list, it saves the row and opens a new one. */
async function setCountedQuantity(quantity) {
    await contains(".o_selected_row [name=inventory_quantity] input").edit(quantity, {
        confirm: false,
    });
}

//-----------------------------------------------------------------------------
// Counted quantity
//-----------------------------------------------------------------------------

/**
 * The widget marks the quant as counted (`inventory_quantity_set`) as soon as
 * the user types a value, even 0, which is also the field's default value.
 * Only that flag tells "counted 0" from "not counted yet".
 */
describe("counted quantity", () => {
    test("typing a counted quantity marks the quant as counted", async () => {
        createQuant(product, stockLocation, 50);
        await mountView({
            type: "list",
            resModel: "stock.quant",
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="product_id"/>
                    <field name="inventory_quantity" widget="counted_quantity_widget"/>
                    <field name="inventory_quantity_set" column_invisible="1"/>
                    <button name="action_apply_inventory" type="object"
                        string="Apply" invisible="not inventory_quantity_set"/>
                </list>`,
        });
        expect("button[name=action_apply_inventory]").toHaveCount(0);

        await contains(".o_data_row td[name=inventory_quantity]").click();
        await setCountedQuantity("23");
        await contains(".o_list_button_save").click();

        expect(".o_data_row td[name=inventory_quantity]").toHaveText("23.00");
        expect("button[name=action_apply_inventory]").toHaveCount(1);
    });

    test("counting 0, the default value, still marks the quant as counted", async () => {
        createQuant(product, stockLocation, 50);
        await mountView({
            type: "list",
            resModel: "stock.quant",
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="product_id"/>
                    <field name="inventory_quantity" widget="counted_quantity_widget"/>
                    <field name="inventory_quantity_set" column_invisible="1"/>
                    <button name="action_apply_inventory" type="object"
                        string="Apply" invisible="not inventory_quantity_set"/>
                </list>`,
        });

        await contains(".o_data_row td[name=inventory_quantity]").click();
        await setCountedQuantity("0");
        await contains(".o_list_button_save").click();

        expect(".o_data_row td[name=inventory_quantity]").toHaveText("0.00");
        expect("button[name=action_apply_inventory]").toHaveCount(1);
    });

    test("clicking the counted quantity without typing doesn't count it", async () => {
        createQuant(product, stockLocation, 50);
        await mountView({
            type: "list",
            resModel: "stock.quant",
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="product_id"/>
                    <field name="inventory_quantity" widget="counted_quantity_widget"/>
                    <field name="inventory_quantity_set" column_invisible="1"/>
                    <button name="action_apply_inventory" type="object"
                        string="Apply" invisible="not inventory_quantity_set"/>
                </list>`,
        });

        await contains(".o_data_row td[name=inventory_quantity]").click();
        await contains("thead").click();

        // Not counted: the cell stays empty rather than showing the default 0.
        expect(".o_data_row td[name=inventory_quantity]").toHaveText("");
        expect("button[name=action_apply_inventory]").toHaveCount(0);
    });
});

//-----------------------------------------------------------------------------
// Adding a line for an existing quant
//-----------------------------------------------------------------------------

describe("adding a line for an existing quant", () => {
    // On mobile, many2one fields open a different picker.
    describe.current.tags("desktop");

    /**
     * Server's `stock.quant.create()` in inventory mode: a line for a product
     * and location that already have a quant updates that quant instead, and
     * returns it. The list tells it apart from a new one by its `write_date`,
     * different from its `create_date`.
     */
    function mockQuantCreate() {
        onRpc("stock.quant", "web_save", ({ args, kwargs }) => {
            const [ids, values] = args;
            if (ids.length) {
                return; // An edit, not a creation: the default behavior.
            }
            const quants = MockServer.env["stock.quant"];
            const [existingQuant] = quants.search_read(
                [
                    ["product_id", "=", values.product_id],
                    ["location_id", "=", values.location_id],
                ],
                ["id"]
            );
            if (!existingQuant) {
                return;
            }
            quants.write([existingQuant.id], {
                inventory_quantity: values.inventory_quantity,
                write_date: "2022-01-04 08:00:00",
            });
            return quants.web_read([existingQuant.id], kwargs.specification);
        });
    }

    test("a new quant is added to the list", async () => {
        const shelf1 = createLocation("Shelf 1");
        const product1 = createProduct("Product 1");
        createProduct("Product 2");
        createQuant(product1, shelf1, 10);
        mockQuantCreate();
        await mountView({
            type: "list",
            resModel: "stock.quant",
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="location_id"/>
                    <field name="product_id"/>
                    <field name="inventory_quantity"/>
                    <field name="create_date" column_invisible="1"/>
                    <field name="write_date" column_invisible="1"/>
                </list>`,
        });
        expect(".o_data_row").toHaveCount(1);

        await contains(".o_list_button_add").click();
        await selectMany2one("location_id", "Shelf 1");
        await selectMany2one("product_id", "Product 2");
        await setCountedQuantity("5");
        await contains(".o_list_button_save").click();

        expect(".o_data_row").toHaveCount(2);
        await animationFrame();
        expect(".o_notification").toHaveCount(0);
    });

    test("an existing quant isn't listed twice", async () => {
        const shelf1 = createLocation("Shelf 1");
        const product1 = createProduct("Product 1");
        createQuant(product1, shelf1, 10, { create_date: "2022-01-03 08:00:00" });
        mockQuantCreate();
        await mountView({
            type: "list",
            resModel: "stock.quant",
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="location_id"/>
                    <field name="product_id"/>
                    <field name="inventory_quantity"/>
                    <field name="create_date" column_invisible="1"/>
                    <field name="write_date" column_invisible="1"/>
                </list>`,
        });

        await contains(".o_list_button_add").click();
        await selectMany2one("location_id", "Shelf 1");
        await selectMany2one("product_id", "Product 1");
        await setCountedQuantity("7");
        await contains(".o_list_button_save").click();

        expect(".o_data_row").toHaveCount(1);
        expect(".o_data_row [name=inventory_quantity]").toHaveText("7.00");
        await animationFrame();
        expect(".o_notification .o_notification_body").toHaveText(
            "This record already exists. You tried to create a record that already exists. " +
                "The existing record was modified instead."
        );
    });

    test("an existing quant in another group stays in sync with its copy", async () => {
        const shelf1 = createLocation("Shelf 1");
        const shelf2 = createLocation("Shelf 2");
        const product1 = createProduct("Product 1");
        const product2 = createProduct("Product 2");
        createProduct("Product 3");
        createQuant(product1, shelf1, 10, { create_date: "2022-01-03 08:00:00" });
        createQuant(product2, shelf2, 10, { create_date: "2022-01-03 08:00:00" });
        mockQuantCreate();
        await mountView({
            type: "list",
            resModel: "stock.quant",
            groupBy: ["location_id"],
            arch: `
                <list editable="bottom" js_class="inventory_report_list">
                    <field name="location_id"/>
                    <field name="product_id"/>
                    <field name="inventory_quantity"/>
                    <field name="create_date" column_invisible="1"/>
                    <field name="write_date" column_invisible="1"/>
                </list>`,
        });

        // Shelf 2's group: Product 2 only.
        await contains(".o_group_header:contains(Shelf 2)").click();
        expect(".o_data_row").toHaveCount(1);

        // A new quant: one more line.
        await contains(".o_group_field_row_add a").click();
        await selectMany2one("product_id", "Product 3");
        await setCountedQuantity("5");
        await contains(".o_list_button_save").click();
        expect(".o_data_row").toHaveCount(2);

        // Shelf 2's existing Product 2 quant: no new line.
        await contains(".o_group_field_row_add a").click();
        await selectMany2one("product_id", "Product 2");
        await setCountedQuantity("6");
        await contains(".o_list_button_save").click();
        expect(".o_data_row").toHaveCount(2);

        // Shelf 1's existing Product 1 quant, not loaded (its group is
        // folded): it's shown here, in the group it was added in.
        await contains(".o_group_field_row_add a").click();
        await selectMany2one("product_id", "Product 1");
        await selectMany2one("location_id", "Shelf 1");
        await setCountedQuantity("8");
        await contains(".o_list_button_save").click();
        expect(".o_data_row").toHaveCount(3);

        // Now loaded in both groups, both show the count, and editing the
        // copy updates the original.
        await contains(".o_group_header:contains(Shelf 1)").click();
        const product1Counts =
            ".o_data_row:has([name=product_id]:contains(Product 1)) td[name=inventory_quantity]";
        expect(product1Counts).toHaveCount(2);
        expect(product1Counts).toHaveText("8.00");
        await contains(`${product1Counts}:eq(1)`).click();
        await setCountedQuantity("9");
        await contains(".o_list_button_save").click();
        expect(product1Counts).toHaveText("9.00");
    });
});

//-----------------------------------------------------------------------------
// Apply All
//-----------------------------------------------------------------------------

/**
 * Clicking "Apply All" while the last quantity is still being typed (no click
 * elsewhere first) must save it before the button's method runs.
 */
test.tags("desktop");
test("applying all new entries at once, right after editing the last one", async () => {
    createProduct("Product 1");
    createProduct("Product 2");
    onRpc("stock.quant", "action_apply_all", () => {
        const quants = MockServer.env["stock.quant"].search_read([], ["inventory_quantity"]);
        expect.step(`apply all: ${quants.map((quant) => quant.inventory_quantity)}`);
        return true;
    });
    await mountView({
        type: "list",
        resModel: "stock.quant",
        arch: `
            <list editable="bottom" js_class="inventory_report_list">
                <header>
                    <button name="action_apply_all" type="object"
                        string="Apply All" display="always"/>
                </header>
                <field name="product_id"/>
                <field name="inventory_quantity" widget="counted_quantity_widget"/>
                <field name="inventory_quantity_set" column_invisible="1"/>
            </list>`,
    });

    await contains(".o_list_button_add").click();
    await selectMany2one("product_id", "Product 1");
    await setCountedQuantity("123");
    await contains(".o_list_button_save").click();
    await waitForNone(".o_list_button_save");

    await contains(".o_list_button_add").click();
    await selectMany2one("product_id", "Product 2");
    await setCountedQuantity("456");
    // Right after typing, without leaving the field.
    await contains("button[name=action_apply_all]").click();

    await expect.waitForSteps(["apply all: 123,456"]);
});
