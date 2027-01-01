import { expect, test } from "@odoo/hoot";
import { animationFrame, queryAllTexts, queryOne, waitFor } from "@odoo/hoot-dom";
import { insertText, undo, redo } from "@html_editor/../tests/_helpers/user_actions";
import { setSelection } from "@html_editor/../tests/_helpers/selection";
import {
    getDragHelper,
    getInnerContent,
    unfoldAllOptionsGroups,
    waitForEndOfOperation,
} from "@html_builder/../tests/helpers";
import { contains, onRpc } from "@web/../tests/web_test_helpers";
import {
    defineWebsiteModels,
    setupWebsiteBuilder,
} from "@website/../tests/builder/website_helpers";

defineWebsiteModels();

test("reorder and toggle portal cards before saving", async () => {
    onRpc("portal.entry", "search_read", () => [
        { id: 1, name: "First", sequence: 10, show_in_portal: true },
        { id: 2, name: "Second", sequence: 20, show_in_portal: true },
        { id: 3, name: "Third", sequence: 30, show_in_portal: true },
    ]);
    onRpc("portal.entry", "web_save_multi", ({ args }) => {
        expect.step("save portal cards");
        expect(args).toEqual([
            [2, 1, 3],
            [
                { sequence: 10, show_in_portal: true },
                { sequence: 20, show_in_portal: true },
                { sequence: 30, show_in_portal: false },
            ],
        ]);
        return [];
    });
    onRpc("ir.ui.view", "save", () => true);

    // Initial order: 1, 2, 3.
    const { getEditor } = await setupWebsiteBuilder(`
        <main>
            <div class="o_portal_wrap">
                <div class="o_portal_cards">
                    <div class="o_portal_index_card" data-id="1"><a>First</a></div>
                    <div class="o_portal_index_card" data-id="2"><a>Second</a></div>
                    <div class="o_portal_index_card" data-id="3"><a>Third</a></div>
                </div>
            </div>
        </main>
    `);
    await contains(":iframe main:has(.o_portal_wrap)").click();

    // Reorder: 2, 1, 3.
    const rowSelector = (id) => `.o_hb_bg_options_container .o_row_draggable[data-id="${id}"]`;
    await contains(`${rowSelector(0)} .o_handle_cell`).dragAndDrop(rowSelector(1));
    expect(":iframe .o_portal_index_card:nth-child(1)").toHaveAttribute("data-id", "2");
    expect(":iframe .o_portal_index_card:nth-child(2)").toHaveAttribute("data-id", "1");
    expect(":iframe .o_portal_index_card:nth-child(3)").toHaveAttribute("data-id", "3");
    expect.verifySteps([]);

    // Undo reorder -> 1, 2, 3.
    undo(getEditor());
    await animationFrame();
    expect(":iframe .o_portal_index_card:nth-child(1)").toHaveAttribute("data-id", "1");
    expect(":iframe .o_portal_index_card:nth-child(2)").toHaveAttribute("data-id", "2");
    expect(":iframe .o_portal_index_card:nth-child(3)").toHaveAttribute("data-id", "3");

    // Redo reorder -> 2, 1, 3.
    redo(getEditor());
    await animationFrame();
    expect(":iframe .o_portal_index_card:nth-child(1)").toHaveAttribute("data-id", "2");
    expect(":iframe .o_portal_index_card:nth-child(2)").toHaveAttribute("data-id", "1");
    expect(":iframe .o_portal_index_card:nth-child(3)").toHaveAttribute("data-id", "3");

    // Toggle 2 -> hidden.
    await contains(`${rowSelector(1)} input[name="show_in_portal"]`).click();
    expect(":iframe .o_portal_index_card[data-id='2']").toHaveClass("d-none");
    expect.verifySteps([]);

    // Toggle 2 again -> shown.
    await contains(`${rowSelector(1)} input[name="show_in_portal"]`).click();
    expect(":iframe .o_portal_index_card[data-id='2']").not.toHaveClass("d-none");
    expect.verifySteps([]);

    // Toggle 3 -> hidden.
    await contains(`${rowSelector(2)} input[name="show_in_portal"]`).click();
    expect(":iframe .o_portal_index_card[data-id='3']").toHaveClass("d-none");
    expect.verifySteps([]);

    // Undo toggle 3 -> shown.
    undo(getEditor());
    await animationFrame();
    expect(":iframe .o_portal_index_card[data-id='3']").not.toHaveClass("d-none");

    // Redo toggle 3 -> hidden.
    redo(getEditor());
    await animationFrame();
    expect(":iframe .o_portal_index_card[data-id='3']").toHaveClass("d-none");

    // Save.
    await contains(".o_hb_snippets_top_actions [data-action='save']").click();
    expect.verifySteps(["save portal cards"]);
});

test("should preview, undo and redo portal card gaps", async () => {
    const { getEditor } = await setupWebsiteBuilder(
        `<main><div class="o_portal_wrap"><div class="o_portal_cards">
            <div class="o_portal_index_card" data-id="1"><a href="#">First</a></div>
        </div></div></main>`,
        // Set an initial gap.
        { styleContent: ":root { font-size: 16px; --portal-card-gap: 1rem; }" }
    );
    const editor = getEditor();
    const builderActions = editor.shared.builderActions;
    const setPortalGapAction = builderActions.getAction("setPortalCardGap");
    const getGap = setPortalGapAction.getValue.bind(setPortalGapAction);
    expect(getGap()).toBe("1rem");

    // Preview a gap, then cancel it.
    const { preview, revert } = editor.shared.history.makePreviewableAsyncOperation(() =>
        setPortalGapAction.apply({ value: "3rem", isPreviewing: true })
    );
    await preview();
    expect(getGap()).toBe("3rem");
    await revert();
    expect(getGap()).toBe("1rem");

    // Change the gap.
    await builderActions.applyAction("setPortalCardGap", { value: "2rem" });
    expect(getGap()).toBe("2rem");

    // Restore the initial gap.
    undo(editor);
    await animationFrame();
    expect(getGap()).toBe("1rem");

    // Restore the changed gap.
    redo(editor);
    await animationFrame();
    expect(getGap()).toBe("2rem");
});

const textThumbnail = "#snippet_content [name='Text'] .o_snippet_thumbnail";
const moveHandle = ".o_overlay_options .o_move_handle";
const dropzone = ":iframe .o_portal_cards > .oe_drop_zone";

const card = (id, attributes = "") =>
    `<div class="o_portal_index_card" data-id="${id}" ${attributes}><a href="#">Card ${id}</a></div>`;
const text = (id, content) =>
    `<div class="o_portal_text" data-id="${id}" data-name="Text">
        <div class="o_portal_text_content" data-oe-model="portal.entry" data-oe-id="${id}"
            data-oe-field="content" data-oe-type="html" data-oe-sanitize="no_block">${content}</div>
    </div>`;

/**
 * Sets up a portal page outside of the savable areas, and adds a step for each
 * request that changes the portal entries.
 */
async function setupPortal(entriesHTML, headerContent = "") {
    onRpc("portal.entry", "search_read", () =>
        [1, 2, 3, 4].map((id) => ({ id, name: `Card ${id}` }))
    );
    for (const method of ["create", "unlink", "web_save_multi"]) {
        onRpc("portal.entry", method, ({ args }) => {
            expect.step([method, ...args]);
            return [];
        });
    }
    const { getEditor } = await setupWebsiteBuilder("", {
        snippets: {
            snippet_content: [
                getInnerContent({
                    name: "Text",
                    content: `<p class="o_snippet_drop_in_only" data-snippet="s_inline_text" data-name="Text">Text</p>`,
                }),
                getInnerContent({
                    name: "Button",
                    content: `<a class="btn" data-snippet="s_button" href="#">Button</a>`,
                }),
            ],
        },
        headerContent,
        footerContent: `<main><div class="o_portal_wrap">
            <div class="o_portal_cards">${entriesHTML}</div>
        </div></main>`,
        styleContent: `
            .o_portal_cards { display: grid; grid-template-columns: repeat(2, 1fr); }
            .o_portal_cards > :not(.o_portal_index_card) { grid-column: 1 / -1; }
            .o_portal_index_card { height: 100px; }
            .d-none { display: none; }
        `,
    });
    return getEditor();
}

const entryIds = () =>
    [...queryOne(":iframe .o_portal_cards").children].map((el) => Number(el.dataset.id));
const save = () => contains(".o_hb_snippets_top_actions [data-action='save']").click();

async function dragTo(source, target) {
    const { moveTo, drop } = await contains(source).drag();
    await moveTo(target);
    await drop(getDragHelper());
    await waitForEndOfOperation();
}

test("drop a text between the portal cards and save it", async () => {
    const editor = await setupPortal(card(1) + card(2) + card(3));
    await dragTo(textThumbnail, `${dropzone}:eq(1)`);
    expect(entryIds()).toEqual([1, 2, -1, 3]);
    expect(":iframe .o_portal_text_content > p").toHaveProperty("isContentEditable", true);

    undo(editor);
    await animationFrame();
    expect(entryIds()).toEqual([1, 2, 3]);
    redo(editor);
    await animationFrame();

    await save();
    const show_in_portal = true;
    expect.verifySteps([
        [
            "web_save_multi",
            [1, 2, 3],
            [
                { sequence: 10, show_in_portal },
                { sequence: 20, show_in_portal },
                { sequence: 40, show_in_portal },
            ],
        ],
        [
            "create",
            [
                {
                    sequence: 30,
                    show_in_portal,
                    category: "text",
                    name: "Text",
                    content: "<p>Text</p>",
                },
            ],
        ],
    ]);
});

test("one dropzone per row of portal cards, for the texts only", async () => {
    await setupPortal(
        card(1) + card(2, `style="display: none"`) + card(3) + card(4) + text(5, "<p>Title</p>")
    );
    const { cancel } = await contains(textThumbnail).drag();
    // Card 2 is hidden, so card 4 is alone on its row.
    const children = [...queryOne(":iframe .o_portal_cards").children].map((el) =>
        el.matches(".oe_drop_zone") ? "zone" : Number(el.dataset.id)
    );
    expect(children).toEqual(["zone", 1, 2, 3, "zone", 4, "zone", 5, "zone"]);
    await cancel();

    await contains("#snippet_content [name='Button'] .o_snippet_thumbnail").drag();
    expect(dropzone).toHaveCount(0);
});

test("name and reorder a portal text in the sidebar", async () => {
    await setupPortal(card(1) + text(5, "<h2>My</h2><p>title</p>") + card(2));
    await contains(":iframe .o_portal_text h2").click();
    await unfoldAllOptionsGroups();
    expect(queryAllTexts(".o_row_draggable .o_hb_list_readonly_item")).toEqual([
        "Card 1",
        "My title",
        "Card 2",
    ]);
    // Unlike the cards, the texts have no visibility toggle.
    expect(".o_row_draggable[data-id='0'] input").toHaveCount(1);
    expect(".o_row_draggable[data-id='1'] input").toHaveCount(0);

    await contains(".o_row_draggable[data-id='1'] .o_handle_cell").dragAndDrop(
        ".o_row_draggable[data-id='0']"
    );
    expect(entryIds()).toEqual([5, 1, 2]);
});

test("the cards omitted from the option keep their position when reordering", async () => {
    await setupPortal(
        card(1) +
            card(2, `data-hidden-by-business-rule="1"`).replace("card", "card d-none") +
            card(3)
    );
    await contains(":iframe .o_portal_index_card a").click();
    await unfoldAllOptionsGroups();
    await contains(".o_row_draggable[data-id='0'] .o_handle_cell").dragAndDrop(
        ".o_row_draggable[data-id='1']"
    );
    expect(entryIds()).toEqual([3, 2, 1]);
});

test("remove a saved portal text", async () => {
    const editor = await setupPortal(card(1) + text(5, "<p>Title</p>"));
    await contains(":iframe .o_portal_text p").click();
    await contains(".o_overlay_options .oe_snippet_remove").click();
    expect(entryIds()).toEqual([1]);
    undo(editor);
    await animationFrame();
    expect(entryIds()).toEqual([1, 5]);
    redo(editor);
    await animationFrame();

    await save();
    expect.verifySteps([
        ["web_save_multi", [1], [{ sequence: 10, show_in_portal: true }]],
        ["unlink", [5]],
    ]);
});

test("move a text from the portal cards to the portal sidebar", async () => {
    await setupPortal(
        card(1) + text(5, "<p>Title</p>"),
        `<div class="o_portal_side_texts" data-category="side_details_text"></div>`
    );
    await contains(":iframe .o_portal_text p").click();
    await dragTo(moveHandle, ":iframe .o_portal_side_texts > .oe_drop_zone");
    expect(entryIds()).toEqual([1]);

    await save();
    const show_in_portal = true;
    expect.verifySteps([
        [
            "web_save_multi",
            [5, 1],
            [
                { sequence: 10, show_in_portal, category: "side_details_text" },
                { sequence: 20, show_in_portal },
            ],
        ],
    ]);
});

test("the powerbox only inserts text in a portal text", async () => {
    const editor = await setupPortal(
        text(5, "<p>Title</p>"),
        `<div class="other" data-oe-model="ir.ui.view" data-oe-id="1" data-oe-field="arch">
            <p>Other</p>
        </div>`
    );
    const getCommands = async (selector) => {
        setSelection({ anchorNode: queryOne(selector).firstChild, anchorOffset: 5 });
        await insertText(editor, "/");
        await waitFor(".o-we-powerbox");
        await animationFrame();
        const commands = queryAllTexts(".o-we-command-name");
        return ["Heading 1", "Media", "Signature", "Alert"].filter((c) => commands.includes(c));
    };
    expect(await getCommands(":iframe .other p")).toEqual([
        "Heading 1",
        "Media",
        "Signature",
        "Alert",
    ]);
    expect(await getCommands(":iframe .o_portal_text p")).toEqual(["Heading 1"]);
});
