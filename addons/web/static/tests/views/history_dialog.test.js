import { after, expect, test } from "@odoo/hoot";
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
    revision_history_metadata = fields.Json();
    _records = [{ id: 1, name: "Partner form" }];
}

defineModels([IrUiView]);

test("version history action menu opens and clears cache on restore", async () => {
    onRpc("get_history_revisions", () => [
        { revision_id: 2, label: "Current version" },
        { revision_id: 1, label: "Earlier version" },
    ]);
    onRpc("get_history_revision", ({ args }) => ({
        content: `<form string="${args[1]}"/>`,
        diff: "",
    }));
    onRpc("restore_history_revision", ({ args }) => {
        expect.step(`restore ${args[1]}`);
        return { clear_cache: "get_views" };
    });
    await mountView({
        type: "form",
        resModel: "ir.ui.view",
        resId: 1,
        arch: `<form><field name="name"/><field name="revision_history_metadata" invisible="1"/></form>`,
        actionMenus: {},
    });
    const onClearCaches = ({ detail }) => expect.step(`clear ${detail}`);
    rpcBus.addEventListener("CLEAR-CACHES", onClearCaches);
    after(() => rpcBus.removeEventListener("CLEAR-CACHES", onClearCaches));

    await toggleActionMenu();
    await contains(".o-dropdown--menu .o_menu_item:contains(Version History)").click();
    await contains(".o_revision_panel_item:contains(Earlier version)").click();
    await contains(".modal-footer .btn-primary:contains(Restore history)").click();
    await contains(".modal-footer .btn-primary:contains(/^Restore$/)").click();

    expect.verifySteps(["restore 1", "clear get_views"]);
    expect(".html-history-dialog").toHaveCount(0);
});
