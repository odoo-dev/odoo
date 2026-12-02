import {
    animationFrame,
    describe,
    expect,
    manuallyDispatchProgrammaticEvent,
    queryOne,
    setInputFiles,
    test,
    waitFor,
} from "@odoo/hoot";
import {
    contains,
    editSearch,
    MockServer,
    onRpc,
    validateSearch,
} from "@web/../tests/web_test_helpers";
import {
    card,
    defineMediaManagerModels,
    EDITED_PARTNER_ID,
    getCardNames,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    PARTNER_IMAGES,
    PNG_DATA_URL,
} from "./media_manager_test_helpers";
import { IMAGE_MIMETYPES } from "@html_editor/main/media/media_manager/helpers";

describe.current.tags("desktop");
defineMediaManagerModels();

const CARD_MENU = ".o-dropdown--kanban-record-menu";
const SIDE_PANEL = ".modal .media-manager-side-panel";

/** The media manager, inserting media in the notes of the edited partner. */
async function openMediaManager({ resId } = {}) {
    const { editor } = await openPartnerForm({ resId });
    await openMediaManagerFromPowerbox(editor);
}

async function openCardMenu(name) {
    await contains(`${card(name)} .o_dropdown_kanban button`).click();
    await waitFor(CARD_MENU);
}

/** The upload route of the editor, creating the attachment on the server. */
function mockUploadRoute() {
    onRpc("/html_editor/attachment/add_data", async (request) => {
        const { params } = await request.json();
        expect.step(`upload ${params.name} on ${params.res_model},${params.res_id}`);
        const id = MockServer.env["ir.attachment"].create({
            name: params.name,
            mimetype: "image/png",
            type: "binary",
            res_model: params.res_model,
            // the server keeps the -1 of a new record, the mock server only
            // accepts the ids of existing records
            res_id: params.res_id > 0 ? params.res_id : false,
            local_url: PNG_DATA_URL,
            image_src: PNG_DATA_URL,
        });
        return MockServer.env["ir.attachment"].read([id], ["name", "mimetype", "image_src"])[0];
    });
}

describe("images", () => {
    test("search the images by name", async () => {
        await openMediaManager();
        await editSearch("logo");
        await validateSearch();
        expect(getCardNames()).toEqual(["logo.png"]);
    });
});

describe("card menu", () => {
    test("opening the menu does not select the image", async () => {
        await openMediaManager();
        await openCardMenu("banner.png");
        expect(".modal .o_select_button").toHaveAttribute("disabled");
    });

    test("preview an image", async () => {
        await openMediaManager();
        await openCardMenu("logo.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Preview image)`).click();
        await waitFor(".o-FileViewer");
        expect(".o-FileViewer-header").toHaveText(/logo\.png/);
        expect(".o-FileViewer img").toHaveCount(1);
    });

    test("delete an image, after confirmation", async () => {
        onRpc("/html_editor/attachment/remove", async (request) => {
            const { params } = await request.json();
            expect.step(`remove ${params.ids}`);
            MockServer.env["ir.attachment"].unlink(params.ids);
            return {};
        });
        await openMediaManager();
        await openCardMenu("banner.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Delete)`).click();
        expect(getCardNames()).toEqual(PARTNER_IMAGES);

        await contains(".modal-footer button:contains(Delete)").click();
        expect(getCardNames()).toEqual(["logo.png", "partner.jpg", "link.png"]);
        expect(MockServer.env["ir.attachment"].search([["id", "=", 1]])).toEqual([]);
        expect.verifySteps(["remove 1"]);
    });

    test("an image used in a view is not deleted: the views are listed", async () => {
        onRpc("/html_editor/attachment/remove", () => ({ 1: [{ id: 7, name: "Home page" }] }));
        await openMediaManager();
        await openCardMenu("banner.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Delete)`).click();
        await contains(".modal-footer button:contains(Delete)").click();
        await waitFor(".modal:contains(Home page)");
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });
});

describe("upload", () => {
    test("upload an image: it is attached to the edited record and displayed", async () => {
        mockUploadRoute();
        await openMediaManager();
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([new File(["x"], "uploaded.png", { type: "image/png" })]);
        await expect.waitForSteps([`upload uploaded.png on res.partner,${EDITED_PARTNER_ID}`]);
        await waitFor(card("uploaded.png"));
    });

    test("upload: several images can be chosen at once, only images", async () => {
        await openMediaManager();
        expect(`${SIDE_PANEL} .o_file_input`).toHaveAttribute("multiple");
        expect(`${SIDE_PANEL} .o_file_input`).toHaveAttribute("accept", IMAGE_MIMETYPES.join(","));
    });

    test("upload an image for a new record", async () => {
        mockUploadRoute();
        await openMediaManager({ resId: false });
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([new File(["x"], "uploaded.png", { type: "image/png" })]);
        await expect.waitForSteps(["upload uploaded.png on res.partner,-1"]);
    });

    test("drop files on the images: only the images are uploaded", async () => {
        mockUploadRoute();
        await openMediaManager();
        const dataTransfer = new DataTransfer();
        dataTransfer.items.add(new File(["x"], "dropped.png", { type: "image/png" }));
        dataTransfer.items.add(new File(["x"], "dropped.pdf", { type: "application/pdf" }));
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .o_kanban_renderer"),
            "dragenter",
            {
                dataTransfer,
            }
        );
        await animationFrame();
        expect(".modal .media-manager-drop-zone").toHaveClass("active");

        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .media-manager-drop-zone"),
            "drop",
            { dataTransfer }
        );
        await expect.waitForSteps([`upload dropped.png on res.partner,${EDITED_PARTNER_ID}`]);
        await animationFrame();
        expect(".modal .media-manager-drop-zone").not.toHaveClass("active");
        await waitFor(card("dropped.png"));
    });

    test("drop an element of the page: nothing is uploaded", async () => {
        mockUploadRoute();
        await openMediaManager();
        // e.g. the image of a card
        const dataTransfer = new DataTransfer();
        dataTransfer.setData("text/uri-list", "/web/image/1");
        dataTransfer.setData("text/html", '<img src="/web/image/1">');
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .o_kanban_renderer"),
            "dragenter",
            {
                dataTransfer,
            }
        );
        await animationFrame();
        expect(".modal .media-manager-drop-zone").not.toHaveClass("active");
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .media-manager-drop-zone"),
            "drop",
            { dataTransfer }
        );
        await animationFrame();
        expect.verifySteps([]);
    });

    test("import from an invalid url", async () => {
        onRpc("/html_editor/attachment/add_url", () => expect.step("add_url"));
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toBeFocused();

        await contains(`${SIDE_PANEL} input[name=url]`).edit("not_an_url", { confirm: false });
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        await waitFor(".o_notification:contains(The provided URL is not valid.)");
        expect.verifySteps([]);
    });
});
