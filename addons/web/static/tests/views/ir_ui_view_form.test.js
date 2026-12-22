import { expect, test } from "@odoo/hoot";
import {
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
    toggleActionMenu,
} from "@web/../tests/web_test_helpers";
import { rpcBus } from "@web/core/network/rpc";

class IrUiView extends models.Model {
    _name = "ir.ui.view";
    name = fields.Char();
    _records = [{ id: 1, name: "Partner form" }];
}

defineModels([IrUiView]);

test("restoring a version clears the cached views", async () => {
    onRpc("get_arch_history", () => [
        { revision_id: 2, label: "Current version" },
        { revision_id: 1, label: "Earlier version" },
    ]);
    onRpc("get_arch_revision", ({ args }) => ({
        content: `<form string="${args[1]}"/>`,
        diff: "",
    }));
    onRpc("restore_arch_revision", ({ args }) => {
        expect.step(`restore ${args[1]}`);
        return null;
    });
    await mountView({
        type: "form",
        resModel: "ir.ui.view",
        resId: 1,
        arch: `<form js_class="ir_ui_view_form"><field name="name"/></form>`,
        actionMenus: {},
    });
    rpcBus.addEventListener("CLEAR-CACHES", ({ detail }) => expect.step(`clear ${detail}`));

    await toggleActionMenu();
    await contains(".o-dropdown--menu .o_menu_item:contains(Version History)").click();
    await contains(".o_revision_panel_item:contains(Earlier version)").click();
    await contains(".modal-footer .btn-primary:contains(Restore history)").click();
    await contains(".modal-footer .btn-primary:contains(/^Restore$/)").click();

    expect.verifySteps(["restore 1", "clear get_views"]);
    expect(".html-history-dialog").toHaveCount(0);
});
