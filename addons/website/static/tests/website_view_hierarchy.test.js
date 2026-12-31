import { animationFrame, describe, expect, test } from "@odoo/hoot";
import { press, queryOne } from "@odoo/hoot-dom";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
    toggleMenuItem,
    toggleSearchBarMenu,
} from "@web/../tests/web_test_helpers";
import "@web_hierarchy/../tests/hierarchy_mock_server";
import "@web_hierarchy/hierarchy_view";
import "@website/views/view_hierarchy/website_view_hierarchy";

class Website extends models.Model {
    _name = "website";
    name = fields.Char();
    _records = [
        { id: 1, name: "Website 1" },
        { id: 2, name: "Website 2" },
    ];
}

class IrUiView extends models.Model {
    _name = "ir.ui.view";
    name = fields.Char();
    key = fields.Char();
    active = fields.Boolean({ default: true });
    arch_updated = fields.Boolean({ default: false });
    inherit_id = fields.Many2one({ string: "Inherited View", relation: "ir.ui.view" });
    website_id = fields.Many2one({ string: "Website", relation: "website" });
    _records = [
        { id: 1, name: "Layout", key: "website.layout", inherit_id: false, website_id: false },
        { id: 2, name: "Header", key: "website.header", inherit_id: 1, website_id: false },
        { id: 3, name: "Header", key: "website.header", inherit_id: 1, website_id: 1 },
        { id: 4, name: "Footer", key: "website.footer", inherit_id: 1, website_id: false },
        {
            id: 5,
            name: "Header Extra",
            key: "website.header_extra",
            inherit_id: 2,
            website_id: false,
        },
        { id: 6, name: "Layout", key: "website.layout", inherit_id: false, website_id: 1 },
    ];
    _views = {
        hierarchy: `
            <hierarchy parent_field="inherit_id" create="0" js_class="website_view_hierarchy" class="o_website_view_hierarchy">
                <templates>
                    <field name="active"/><field name="arch_updated"/><field name="inherit_id"/>
                    <t t-name="card"><field name="name"/><field name="key"/><field name="website_id"/></t>
                </templates>
            </hierarchy>`,
        search: `<search><field name="name"/><filter string="Active" name="active" domain="[('active', '=', True)]"/></search>`,
    };
}

defineMailModels();
defineModels([Website, IrUiView]);
describe.current.tags("desktop");

test("COW website filter sends hierarchy_website_id and persists across search updates", async () => {
    onRpc("hierarchy_read", ({ kwargs }) =>
        expect.step(kwargs.context?.hierarchy_website_id || false)
    );
    await mountView({ type: "hierarchy", resModel: "ir.ui.view" });
    expect.verifySteps([false]);
    expect(".o_website_hierarchy_filter").toHaveText("All Websites");

    await contains(".o_website_hierarchy_filter").click();
    await contains(".o-dropdown--menu .dropdown-item:contains('Website 1')").click();
    await animationFrame();
    expect.verifySteps([1]);
    expect(".o_website_hierarchy_filter").toHaveText("Website 1");

    await toggleSearchBarMenu();
    await toggleMenuItem("Active");
    await animationFrame();
    expect.verifySteps([1]);

    await contains(".o_website_hierarchy_filter").click();
    await contains(".o-dropdown--menu .dropdown-item:contains('All Websites')").click();
    await animationFrame();
    expect.verifySteps([false]);
});

test("search-jump highlights matches, cycles with Enter/Tab/Shift+Tab, and pans canvas", async () => {
    await mountView({ type: "hierarchy", resModel: "ir.ui.view" });
    const input = ".o_website_view_hierarchy_search input";
    const canvas = queryOne(".o_hierarchy_canvas");
    const transformBefore = canvas.style.transform;

    await contains(input).edit("header", { confirm: false });
    await press("Enter");
    await animationFrame();
    expect(".o_search_jump_count").toHaveText("1/3");
    expect(".o_hierarchy_node_container[data-id='2'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );
    expect(canvas.style.transform).toInclude("translate(");
    expect(canvas.style.transform).not.toBe(transformBefore);

    await press("Tab");
    await animationFrame();
    expect(".o_search_jump_count").toHaveText("2/3");
    expect(".o_hierarchy_node_container[data-id='3'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );

    await press("Tab");
    await animationFrame();
    expect(".o_search_jump_count").toHaveText("3/3");
    expect(".o_hierarchy_node_container[data-id='5'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );

    await press("Tab", { shiftKey: true });
    await animationFrame();
    expect(".o_search_jump_count").toHaveText("2/3");
    expect(".o_hierarchy_node_container[data-id='3'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );

    await contains(input).edit("4", { confirm: false });
    await press("Enter");
    await animationFrame();
    expect(".o_search_jump_count").toHaveText("1/1");
    expect(".o_hierarchy_node_container[data-id='4'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );

    await contains(input).edit("nonexistent", { confirm: false });
    await press("Enter");
    await animationFrame();
    expect(".o_search_found").toHaveCount(0);
    expect(`${input}.o_not_found`).toHaveCount(1);

    await press("Escape");
    await animationFrame();
    expect(`${input}.o_not_found`).toHaveCount(0);
    expect(queryOne(input).value).toBe("");

    // Multiple root trees banner jumps to and highlights the clicked sibling root
    expect(".o_website_hierarchy_siblings .o_load_hierarchy").toHaveCount(2);
    await contains(
        ".o_website_hierarchy_siblings .o_load_hierarchy:contains('[Website 1]')"
    ).click();
    await animationFrame();
    expect(".o_hierarchy_node_container[data-id='6'] .o_hierarchy_node.o_search_found").toHaveCount(
        1
    );
    expect(".o_search_jump_count").toHaveCount(0);
});
