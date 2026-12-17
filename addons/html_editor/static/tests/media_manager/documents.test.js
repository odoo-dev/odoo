import {
    animationFrame,
    describe,
    expect,
    manuallyDispatchProgrammaticEvent,
    queryAll,
    queryOne,
    setInputFiles,
    test,
    waitFor,
    waitForNone,
} from "@odoo/hoot";
import { contains, MockServer, onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { renderStaticFileBox } from "@html_editor/main/media/media_dialog/document_selector";
import { FilePlugin } from "@html_editor/main/media/file_plugin";
import { EmbeddedFilePlugin } from "@html_editor/others/embedded_components/plugins/embedded_file_plugin/embedded_file_plugin";
import { MAIN_EMBEDDINGS } from "@html_editor/others/embedded_components/embedding_sets";
import { EMBEDDED_COMPONENT_PLUGINS } from "@html_editor/plugin_sets";
import { IMAGE_MIMETYPES } from "@html_editor/utils/image";
import { setupEditor } from "../_helpers/editor";
import { execCommand } from "../_helpers/userCommands";
import {
    card,
    CARD,
    defineMediaManagerModels,
    DOCUMENT_CARD,
    documentCard,
    EDITED_PARTNER_ID,
    getCardNames,
    getDocumentNames,
    openMediaManagerFromImageToolbar,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    PARTNER_DOCUMENTS,
    PARTNER_IMAGES,
    PARTNER_WITH_IMAGE_ID,
    PNG_DATA_URL,
    VIDEO_CARD,
    waitForMediaManager,
    YOUTUBE_URL,
} from "./media_manager_test_helpers";

describe.current.tags("desktop");
defineMediaManagerModels();

const NOTES = "[name='comment'] .odoo-editor-editable";
const SIDE_PANEL = ".modal .media-manager-side-panel";
const DOCUMENT_URL = "https://example.com/files/terms.pdf";

async function clickDocument(name) {
    await contains(`${documentCard(name)} .o_kanban_image`).click();
}

/** Replace a file box added in the notes of the edited partner. */
async function replaceFileBox() {
    const { editor } = await openPartnerForm();
    const fileBox = renderStaticFileBox("old.pdf", "application/pdf", "/web/content/99", 99);
    queryOne(`${NOTES} p`).append(fileBox);
    editor.shared.history.commit();
    editor.shared.media.openMediaDialog({ node: fileBox });
    await waitForMediaManager();
}

/** The upload route of the editor, creating the attachment on the server. */
function mockUploadRoute() {
    onRpc("/html_editor/attachment/add_data", async (request) => {
        const { params } = await request.json();
        expect(params).toMatchObject({ res_model: "res.partner", res_id: EDITED_PARTNER_ID });
        expect.step(`upload ${params.name} is_image=${params.is_image}`);
        const id = MockServer.env["ir.attachment"].create({
            name: params.name,
            mimetype: params.is_image ? "image/png" : "application/pdf",
            type: "binary",
            res_model: params.res_model,
            res_id: params.res_id,
            local_url: PNG_DATA_URL,
            image_src: params.is_image ? PNG_DATA_URL : false,
        });
        return MockServer.env["ir.attachment"].read([id], ["name", "mimetype", "image_src"])[0];
    });
}

function mockAddUrlRoute() {
    onRpc("/html_editor/attachment/add_url", async (request) => {
        const { params } = await request.json();
        expect.step(`add_url ${params.url} is_media=${!!params.is_media}`);
        return {};
    });
}

/** @param {string} loadableUrl the only url an image can be loaded from */
function mockImageLoading(loadableUrl) {
    patchWithCleanup(window, {
        Image: class {
            set src(src) {
                Promise.resolve().then(() =>
                    src === loadableUrl ? this.onload() : this.onerror()
                );
            }
        },
    });
}

async function dropFiles(files) {
    const dataTransfer = new DataTransfer();
    for (const file of files) {
        dataTransfer.items.add(file);
    }
    const dispatch = (selector, type) =>
        manuallyDispatchProgrammaticEvent(queryOne(selector), type, { dataTransfer });
    await dispatch(".modal .o_kanban_renderer", "dragenter");
    await animationFrame();
    expect(".modal .media-manager-drop-zone").toHaveClass("active");
    await dispatch(".modal .media-manager-drop-zone", "drop");
}

describe("insert", () => {
    test("the documents are listed with the images and the videos", async () => {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        expect(getDocumentNames()).toEqual(PARTNER_DOCUMENTS);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
        expect(VIDEO_CARD).toHaveCount(2);
    });

    test("insert a public and a private document", async () => {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await clickDocument("document.pdf");
        await clickDocument("contract.txt");
        await contains(".modal .o_select_button:enabled").click();
        await waitForNone(".modal");
        const links = queryAll(`${NOTES} .o_file_box a`);
        expect(links.map((a) => a.textContent.trim())).toEqual(["document.pdf", "contract.txt"]);
        expect(links.map((a) => a.getAttribute("href"))).toEqual([
            "/web/content/5?unique=checksum_5&download=true",
            "/web/content/13?unique=checksum_13&download=true&access_token=token_13",
        ]);
        // linked to the edited record when it is saved
        expect(`${NOTES} .o_file_box[data-attachment-id='13']`).toHaveClass(
            "o_attachment_pending_record_id"
        );
    });

    test("an uploaded video is inserted as a document", async () => {
        const { editor } = await openPartnerForm();
        MockServer.env["ir.attachment"].create({
            name: "holidays.mp4",
            mimetype: "video/mp4",
            type: "binary",
            public: true,
        });
        await openMediaManagerFromPowerbox(editor);
        await clickDocument("holidays.mp4");
        await contains(".modal .o_select_button:enabled").click();
        await waitFor(`${NOTES} .o_file_box:contains(holidays.mp4)`);
        expect(".o_video_options_dialog").toHaveCount(0);
    });

    test("the link of a video file is a document when the video files are not allowed", async () => {
        // as in the html fields, see `allowVideoFile`
        const { editor } = await openPartnerForm();
        MockServer.env["ir.attachment"].create({
            name: "holidays.mp4",
            mimetype: "video/mp4",
            type: "url",
            url: "https://example.com/holidays.mp4",
            public: true,
        });
        await openMediaManagerFromPowerbox(editor);
        await clickDocument("holidays.mp4");
        await contains(".modal .o_select_button:enabled").click();
        await waitFor(`${NOTES} .o_file_box:contains(holidays.mp4)`);
    });

    test("insert an embedded file with the EmbeddedFilePlugin", async () => {
        const { editor } = await setupEditor("<p>[]<br></p>", {
            config: {
                includePlugins: [EmbeddedFilePlugin, ...EMBEDDED_COMPONENT_PLUGINS],
                excludePlugins: [FilePlugin],
                resources: { embedded_components: MAIN_EMBEDDINGS },
            },
        });
        execCommand(editor, "insertMedia");
        await waitForMediaManager();
        await clickDocument("document.pdf");
        await contains(".modal .o_select_button:enabled").click();
        await waitFor("[data-embedded='file'] .o_file_name:contains(document.pdf)");
        expect("[data-embedded='file']").toHaveCount(1);
        expect(".o_file_box:not([data-embedded])").toHaveCount(0);
    });

    test("no document in an editor without the FilePlugin", async () => {
        const { editor } = await setupEditor("<p>[]<br></p>", {
            config: { excludePlugins: [FilePlugin] },
        });
        execCommand(editor, "insertMedia");
        await waitForMediaManager();
        expect(card("logo.png")).toHaveCount(1);
        expect(DOCUMENT_CARD).toHaveCount(0);
    });

    for (const option of ["allowFile", "allowMediaDocuments"]) {
        test(`no document with '${option}' = false`, async () => {
            const { editor } = await openPartnerForm({
                arch: /* xml */ `
                    <form>
                        <field name="comment" widget="html" options="{'${option}': False}"/>
                    </form>`,
            });
            await openMediaManagerFromPowerbox(editor);
            expect(getCardNames()).toEqual(PARTNER_IMAGES);
            expect(DOCUMENT_CARD).toHaveCount(0);
            expect(`${SIDE_PANEL} .btn-import-document-url`).toHaveCount(0);
            expect(`${SIDE_PANEL} button:contains(Hide Documents)`).toHaveCount(0);
        });
    }
});

describe("replace", () => {
    test("a document is replaced by a document", async () => {
        await replaceFileBox();
        expect(getDocumentNames()).toEqual(PARTNER_DOCUMENTS);
        expect(CARD).toHaveCount(PARTNER_DOCUMENTS.length);
        expect(`${SIDE_PANEL} .btn-import-document-url`).toHaveCount(1);
        expect(`${SIDE_PANEL} .btn-import-url`).toHaveCount(0);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveCount(0);
        expect(`${SIDE_PANEL} button:contains(Hide Documents)`).toHaveCount(0);

        await clickDocument("document.pdf");
        await waitForNone(".modal");
        expect(`${NOTES} .o_file_box`).toHaveCount(1);
        expect(`${NOTES} .o_file_box a`).toHaveText("document.pdf");
        expect(`${NOTES} .o_file_box`).toHaveAttribute("data-attachment-id", "5");
    });

    test("an image is not replaced by a document", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        expect(card("logo.png")).toHaveCount(1);
        expect(DOCUMENT_CARD).toHaveCount(0);
        expect(`${SIDE_PANEL} .btn-import-document-url`).toHaveCount(0);
    });

    test("a document is not replaced in an editor without documents", async () => {
        const { editor, el } = await setupEditor("<p>a[]</p>", {
            config: { excludePlugins: [FilePlugin] },
        });
        const fileBox = renderStaticFileBox("old.pdf", "application/pdf", "/web/content/99", 99);
        el.querySelector("p").append(fileBox);
        editor.shared.media.openMediaDialog({ node: fileBox });
        await animationFrame();
        expect(".modal").toHaveCount(0);
        expect(".o_file_box").toHaveText("old.pdf");
    });
});

describe("cards", () => {
    test("the name of a document is always visible", async () => {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        const name = ".o_kanban_details_wrapper > [title]";
        expect(`${documentCard("document.pdf")} ${name}`).toBeVisible();
        expect(`${card("logo.png")} ${name}`).toHaveCount(1);
        expect(`${card("logo.png")} ${name}`).not.toBeVisible();
    });

    test("an image the browsers cannot display has the icon of its type", async () => {
        const { editor } = await openPartnerForm();
        MockServer.env["ir.attachment"].create({
            name: "design.psd",
            mimetype: "image/vnd.adobe.photoshop",
            type: "binary",
            public: true,
            local_url: "/web/image/99",
        });
        await openMediaManagerFromPowerbox(editor);
        expect(documentCard("design.psd")).toHaveCount(1);
        expect(`${documentCard("design.psd")} .o_kanban_image img`).toHaveCount(0);
    });

    test("hide the documents, then show them again", async () => {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        expect(getDocumentNames()).toEqual(PARTNER_DOCUMENTS);
        await contains(`${SIDE_PANEL} button:contains(Hide Documents)`).click();
        expect(DOCUMENT_CARD).toHaveCount(0);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
        expect(VIDEO_CARD).toHaveCount(2);

        await contains(`${SIDE_PANEL} button:contains(Hide Documents)`).click();
        expect(getDocumentNames()).toEqual(PARTNER_DOCUMENTS);
    });
});

describe("upload", () => {
    test("upload an image and a document", async () => {
        mockUploadRoute();
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        expect(`${SIDE_PANEL} .o_file_input`).not.toHaveAttribute("accept");
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([
            new File(["x"], "new.pdf", { type: "application/pdf" }),
            new File(["x"], "new.png", { type: "image/png" }),
        ]);
        await expect.waitForSteps([
            "upload new.png is_image=true",
            "upload new.pdf is_image=false",
        ]);
        await waitFor(documentCard("new.pdf"));
        await waitFor(card("new.png"));
    });

    test("drop an image and a document", async () => {
        mockUploadRoute();
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await dropFiles([
            new File(["x"], "new.pdf", { type: "application/pdf" }),
            new File(["x"], "new.png", { type: "image/png" }),
        ]);
        await expect.waitForSteps([
            "upload new.png is_image=true",
            "upload new.pdf is_image=false",
        ]);
    });

    test("replacing a document: the images are refused, as they would not be listed", async () => {
        mockUploadRoute();
        await replaceFileBox();
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([
            new File(["x"], "new.pdf", { type: "application/pdf" }),
            new File(["x"], "new.png", { type: "image/png" }),
        ]);
        await waitFor(".o_notification:contains(new.png)");
        await expect.waitForSteps(["upload new.pdf is_image=false"]);
        await waitFor(documentCard("new.pdf"));
    });

    test("replacing an image: only images can be chosen", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        expect(`${SIDE_PANEL} .o_file_input`).toHaveAttribute("accept", IMAGE_MIMETYPES.join(","));
    });
});

describe("import a link", () => {
    async function importDocumentLink(url) {
        await contains(`${SIDE_PANEL} .btn-import-document-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toHaveAttribute("placeholder", "Document url...");
        await contains(`${SIDE_PANEL} input[name=url]`).edit(url, { confirm: false });
    }

    test("import the link of a document", async () => {
        mockAddUrlRoute();
        mockImageLoading("");
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await importDocumentLink(DOCUMENT_URL);
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-document-url`).click();
        await expect.waitForSteps([`add_url ${DOCUMENT_URL} is_media=false`]);
    });

    test("the link of a document is not imported as an image", async () => {
        mockAddUrlRoute();
        mockImageLoading("");
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(DOCUMENT_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_warning`);

        // the status follows the kind of link
        await contains(`${SIDE_PANEL} .btn-import-document-url`).click();
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        expect.verifySteps([]);
    });

    for (const [kind, url] of [
        ["image", "https://example.com/image.png"],
        ["video", YOUTUBE_URL],
    ]) {
        test(`replacing a document: the link of the ${kind} is refused`, async () => {
            mockAddUrlRoute();
            mockImageLoading("https://example.com/image.png");
            await replaceFileBox();
            await importDocumentLink(url);
            await waitFor(`${SIDE_PANEL} .o_we_url_warning`);
            await contains(`${SIDE_PANEL} .btn-import-document-url`).click();
            await waitFor(".o_notification:contains(The provided URL is not valid.)");
            expect.verifySteps([]);
        });
    }
});
