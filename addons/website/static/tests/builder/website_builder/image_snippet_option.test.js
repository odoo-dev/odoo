import { expect, test } from "@odoo/hoot";
import { contains, MockServer } from "@web/../tests/web_test_helpers";
import {
    card,
    waitForMediaManager,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";
import { patch } from "@web/core/utils/patch";
import {
    defineWebsiteModels,
    setupWebsiteBuilder,
} from "@website/../tests/builder/website_helpers";
import {
    addBuilderPlugin,
    getDragHelper,
    waitForEndOfOperation,
} from "@html_builder/../tests/helpers";
import { withSequence } from "@html_editor/utils/resource";
import { Plugin } from "@html_editor/plugin";
import { BlockTabPlugin } from "@html_builder/plugins/block_tab_plugin";

defineWebsiteModels();

/** An image of the media library, that can be converted to webp. */
function addLibraryImage() {
    MockServer.env["ir.attachment"].create({
        name: "logo2.png",
        mimetype: "image/png",
        type: "binary",
        public: true,
        local_url: "/web/static/img/logo2.png",
        image_src: "/web/static/img/logo2.png",
    });
}

test("Drag & drop an 'Image' snippet opens the dialog to select an image", async () => {
    const { getEditableContent } = await setupWebsiteBuilder(`<div><p>Text</p></div>`);
    addLibraryImage();
    const contentEl = getEditableContent();
    expect(contentEl).toHaveInnerHTML(`<div><p>Text</p></div>`);
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    const { moveTo, drop } = await contains(
        ".o_website_builder_sidebar [name='Image'] .o_snippet_thumbnail"
    ).drag();
    expect(":iframe .oe_drop_zone:nth-child(1)").toHaveCount(1);
    expect(":iframe .oe_drop_zone:nth-child(3)").toHaveCount(1);

    await moveTo(":iframe .oe_drop_zone");
    expect(":iframe .oe_drop_zone.invisible:nth-child(1)").toHaveCount(1);
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    await drop(getDragHelper());
    await waitForMediaManager();
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    await contains(`${card("logo2.png")} .o_kanban_image`).click();
    await waitForEndOfOperation();
    expect(".modal").toHaveCount(0);

    expect(":iframe div img[src^='data:image/webp;base64,']").toHaveCount(1);
    expect(":iframe img").toHaveCount(1);
    expect(".o_website_builder_sidebar [data-icon='undo']").toBeEnabled();
});

test("Drag & drop an 'Image' snippet does not add a commit in the history if we cancel the dialog", async () => {
    const { getEditableContent } = await setupWebsiteBuilder(`<div><p>Text</p></div>`);
    const contentEl = getEditableContent();
    expect(contentEl).toHaveInnerHTML(`<div><p>Text</p></div>`);
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    const { moveTo, drop } = await contains(
        ".o_website_builder_sidebar [name='Image'] .o_snippet_thumbnail"
    ).drag();
    expect(":iframe .oe_drop_zone:nth-child(1)").toHaveCount(1);
    expect(":iframe .oe_drop_zone:nth-child(3)").toHaveCount(1);

    await moveTo(":iframe .oe_drop_zone");
    expect(":iframe .oe_drop_zone.invisible:nth-child(1)").toHaveCount(1);
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    await drop(getDragHelper());
    await waitForMediaManager();
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();

    await contains(".modal button.btn-close").click();
    expect(".modal").toHaveCount(0);
    await waitForEndOfOperation();

    expect(contentEl).toHaveInnerHTML(`<div><p>Text</p></div>`);
    expect(".o_website_builder_sidebar [data-icon='undo']").not.toBeEnabled();
});

test("Check that all the `on_snippet_dropped_handlers` work with the correct snippet when dropping a snippet", async () => {
    class AddClassOnSnippetDroppedPlugin extends Plugin {
        static id = "AddClassOnSnippetDroppedPlugin";
        resources = {
            on_snippet_dropped_handlers: withSequence(30, ({ snippetEl }) => {
                snippetEl.classList.add("snippet-added");
            }),
        };
    }
    patch(BlockTabPlugin.prototype, {
        async processDroppedSnippet(snippetEl, cancelInsertion, dragState) {
            await super.processDroppedSnippet(snippetEl, cancelInsertion, dragState);
            expect.step(
                dragState.draggedEl.classList.contains("snippet-added") ? "snippet-added" : ""
            );
        },
    });
    addBuilderPlugin(AddClassOnSnippetDroppedPlugin);
    const { waitSidebarUpdated } = await setupWebsiteBuilder(`<div><p>Text</p></div>`);
    addLibraryImage();
    const { moveTo, drop } = await contains(
        ".o_website_builder_sidebar [name='Image'] .o_snippet_thumbnail"
    ).drag();
    await moveTo(":iframe .oe_drop_zone");
    await drop(getDragHelper());
    await waitForMediaManager();
    await contains(`${card("logo2.png")} .o_kanban_image`).click();
    await waitSidebarUpdated();
    await expect.waitForSteps(["snippet-added"]);
    expect(":iframe img").toHaveClass("snippet-added");
});
