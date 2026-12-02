import { EDITABLE_MEDIA_CLASS } from "@html_editor/utils/dom_info";
import { describe, expect, test } from "@odoo/hoot";
import { click, press, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { animationFrame, tick } from "@odoo/hoot-mock";
import {
    contains,
    getService,
    makeTestApp,
    mockService,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { session } from "@web/session";
import { MediaManagerPlugin } from "@html_editor/backend/media_manager/media_manager_plugin";
import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { cleanHints } from "../_helpers/dispatch";
import { base64Img, setupEditor, testEditor } from "../_helpers/editor";
import { getContent } from "../_helpers/selection";
import { expectElementCount } from "../_helpers/ui_expectations";
import { deleteBackward, deleteForward, insertText } from "../_helpers/user_actions";
import { delay } from "@web/core/utils/concurrency";
import { ImageCrop } from "@html_editor/main/media/image_crop";
import {
    card,
    defineMediaManagerModels,
    PNG_DATA_URL,
    waitForMediaManager,
} from "../media_manager/media_manager_test_helpers";

describe("media manager", () => {
    defineMediaManagerModels();

    test.tags("focus required");
    test("Selection is collapsed after the image after replacing it", async () => {
        const { el } = await setupEditor(
            `<p>abc<img class="img-fluid" src="/web/static/img/logo.png">def</p>`
        );
        await click("img");
        await waitFor(".o-we-toolbar");
        await click("button[name='replace_image']");
        await waitForMediaManager();
        await click(`${card("logo.png")} .o_kanban_image`);
        await waitFor(".odoo-editor-editable img[data-attachment-id='2']");
        expect(getContent(el).replace(/<img.*?>/, "<img>")).toBe("<p>abc<img>[]def</p>");
    });

    test.tags("focus required");
    test("Can insert an image, and selection should be collapsed after it", async () => {
        const { editor, el } = await setupEditor("<p>a[]bc</p>");
        await insertText(editor, "/image");
        await expectElementCount(".o-we-powerbox", 1);
        await press("Enter");
        await waitForMediaManager();
        await contains(`${card("logo.png")} .o_kanban_image`).click();
        await contains(".modal .o_select_button:enabled").click();
        await waitFor(".odoo-editor-editable img[data-attachment-id='2']");
        expect(".odoo-editor-editable img").toHaveAttribute("src", PNG_DATA_URL);
        expect(getContent(el).replace(/<img.*?>/, "<img>")).toBe("<p>a<img>[]bc</p>");
    });

    // On mobile, the search input is hidden behind the control panel toggle.
    test.tags("desktop");
    test("press escape to close the media manager", async () => {
        const { editor, el } = await setupEditor("<p>a[]bc</p>");
        await insertText(editor, "/image");
        await waitFor(".o-we-powerbox");
        await press("Enter");
        await waitForMediaManager();
        expect(".modal .o_searchview_input").toBeFocused();

        await press("escape");
        await waitForNone(".modal");
        expect(getContent(el)).toBe("<p>a[]bc</p>");
    });

    test("double-click on an image of the media manager replaces the image only once", async () => {
        patchWithCleanup(MediaManagerPlugin.prototype, {
            onSaveMediaDialog(element) {
                expect.step(`save ${element.dataset.attachmentId}`);
                return super.onSaveMediaDialog(...arguments);
            },
        });
        await setupEditor(`<p><img class="img-fluid" src="/web/static/img/logo.png"></p>`);
        await click("img");
        await waitFor(".o-we-toolbar");
        await click("button[name='replace_image']");
        await waitForMediaManager();
        // the second click of a double-click, after the first one is handled
        const cardImage = queryOne(`${card("logo.png")} .o_kanban_image`);
        await click(cardImage);
        await animationFrame();
        await click(cardImage);
        await waitForNone(".modal");
        expect(".odoo-editor-editable img").toHaveAttribute("data-attachment-id", "2");
        expect.verifySteps(["save 2"]);
    });
});

// TODO task-6089891: enable it once the icons have their own picker.
test.skip("Replace an image by icon should remove invalid classes", async () => {
    onRpc("ir.attachment", "search_read", () => []);
    await setupEditor(`<p><img class="img-fluid w-100" src="/web/static/img/logo.png"></p>`);
    expect("img[src='/web/static/img/logo.png']").toHaveCount(1);
    expect("img[src='/web/static/img/logo.png']").toHaveClass("img-fluid w-100");
    await click("img");
    await tick(); // selectionchange
    await waitFor(".o-we-toolbar");
    expect("button[name='replace_image']").toHaveCount(1);
    await click("button[name='replace_image']");
    await animationFrame();
    await click(".nav-link:contains('Icons')");
    await animationFrame();
    await click("span[data-icon='mail']");
    await animationFrame();
    expect("img[src='/web/static/img/logo.png']").toHaveCount(0);
    expect("p > span[data-icon='mail']").toHaveCount(1);
    expect("p > span[data-icon='mail']").not.toHaveClass("img-fluid");
    expect("p > span[data-icon='mail']").not.toHaveClass("w-100");
});

// TODO task-6089891: enable it once the icons have their own picker.
test.skip("should not preserve image styles when replacing an image with an icon", async () => {
    onRpc("ir.attachment", "search_read", () => []);
    const { el } = await setupEditor(
        `<p><img class="img-fluid" src="/web/static/img/logo.png" style="width: 25%; transform: scaleX(2) scaleY(1);"></p>`
    );
    expect("img[src='/web/static/img/logo.png']").toHaveCount(1);
    await click("img");
    await tick(); // selectionchange
    await waitFor(".o-we-toolbar");
    expect("button[name='replace_image']").toHaveCount(1);
    await click("button[name='replace_image']");
    await animationFrame();
    await click(".nav-link:contains('Icons')");
    await animationFrame();
    await click("[data-icon='local_bar']");
    await animationFrame();
    expect(getContent(el).replace(/<img.*?>/, "<img>")).toBe(
        `<p>\ufeff[<span class="oi" data-icon="local_bar" style="" contenteditable="false">\u200b</span>]\ufeff</p>`
    );
});

// TODO task-6089891: enable it once the icons have their own picker.
test.skip("should not preserve image shape classes when replacing an image with an icon", async () => {
    onRpc("ir.attachment", "search_read", () => []);
    const { el } = await setupEditor(
        `<p><img class="img-fluid rounded rounded-circle shadow img-thumbnail" src="/web/static/img/logo.png"></p>`
    );
    expect("img[src='/web/static/img/logo.png']").toHaveCount(1);
    await click("img");
    await tick(); // selectionchange
    await expectElementCount(".o-we-toolbar button[name='replace_image']", 1);
    await click("button[name='replace_image']");
    await animationFrame();
    await click(".nav-link:contains('Icons')");
    await animationFrame();
    await click("[data-icon='local_bar']");
    await animationFrame();
    expect(getContent(el).replace(/<img.*?>/, "<img>")).toBe(
        `<p>\ufeff[<span class="oi" data-icon="local_bar" contenteditable="false">\u200b</span>]\ufeff</p>`
    );
});

describe("Powerbox search keywords", () => {
    test("Image and Icon are keywords for the Media command of the media dialog", async () => {
        const { editor } = await setupEditor("<p>[]<br></p>", {
            config: { includePlugins: [MediaPlugin], excludePlugins: [MediaManagerPlugin] },
        });
        await insertText(editor, "/");
        for (const word of ["image", "icon"]) {
            await insertText(editor, word);
            await animationFrame();
            expect(".active .o-we-command-name").toHaveText("Media");
            // delete the keyword to try the next one
            for (let i = 0; i < word.length; i++) {
                await press("backspace");
            }
        }
    });
});

describe("(non-)editable media", () => {
    describe.tags("desktop");
    describe("toolbar", () => {
        test("toolbar should open when clicking on an image in an editable context", async () => {
            const { editor } = await setupEditor(
                `<div contenteditable="true"><img src="${base64Img}"></div>`
            );
            await click("img");
            await animationFrame();
            await expectElementCount(".o-we-toolbar", 1);
            // Now pressing the delete button should remove the image.
            await click(".o-we-toolbar button[name='image_delete']");
            cleanHints(editor);
            expect(getContent(editor.editable)).toBe(
                `<div contenteditable="true" class="o-paragraph">[]<br></div>`
            );
        });
        test("toolbar should not open when clicking on an image in an non-editable context", async () => {
            const { editor } = await setupEditor(
                `<div contenteditable="false"><img src="${base64Img}"></div>`
            );
            await click("img");
            await animationFrame();
            await expectElementCount(".o-we-toolbar", 0);
            expect(getContent(editor.editable)).toBe(
                `<p data-selection-placeholder=""><br></p><div contenteditable="false">[<img src="${base64Img}">]</div><p data-selection-placeholder=""><br></p>`
            );
        });
        test("toolbar should open when clicking on an editable image in a non-editable context", async () => {
            const { editor } = await setupEditor(
                `<div contenteditable="false"><img src="${base64Img}" class="${EDITABLE_MEDIA_CLASS}"></div>`
            );
            await click("img");
            await animationFrame();
            await expectElementCount(".o-we-toolbar", 1);
            // Now pressing the delete button should remove the image.
            await click(".o-we-toolbar button[name='image_delete']");
            await tick(); // selectionchange
            expect(getContent(editor.editable)).toBe(
                `<p data-selection-placeholder=""><br></p><div contenteditable="false">[]<br></div><p data-selection-placeholder=""><br></p>`
            );
        });
    });
    describe("delete", () => {
        test("delete should remove an image in an editable context (1)", async () => {
            const contentBefore = `<div contenteditable="true"><img src="${base64Img}"></div>`;
            const contentAfter = `<div contenteditable="true">[]<br></div>`;
            // Forward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteForward(editor);
                },
                contentAfter,
            });
        });
        test("delete should remove an image in an editable context (2)", async () => {
            const contentBefore = `<div contenteditable="true"><img src="${base64Img}"></div>`;
            const contentAfter = `<div contenteditable="true">[]<br></div>`;
            // Backward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteBackward(editor);
                },
                contentAfter,
            });
        });
        test("delete should not remove an image in an non-editable context (1)", async () => {
            const contentBefore = `<div contenteditable="false"><img src="${base64Img}"></div>`;
            // Forward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteForward(editor);
                },
                contentAfter: `<div contenteditable="false">[<img src="${base64Img}">]</div>`,
            });
        });
        test("delete should not remove an image in an non-editable context (2)", async () => {
            const contentBefore = `<div contenteditable="false"><img src="${base64Img}"></div>`;
            // Backward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteBackward(editor);
                },
                contentAfter: `<div contenteditable="false">[<img src="${base64Img}">]</div>`,
            });
        });
        test("delete should remove an editable image in a non-editable context (1)", async () => {
            const contentBefore = `<div contenteditable="false"><img src="${base64Img}" class="${EDITABLE_MEDIA_CLASS}"></div>`;
            const contentAfter = `<div contenteditable="false">[]<br></div>`;
            // Forward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteForward(editor);
                },
                contentAfter,
            });
        });
        test("delete should remove an editable image in a non-editable context (2)", async () => {
            const contentBefore = `<div contenteditable="false"><img src="${base64Img}" class="${EDITABLE_MEDIA_CLASS}"></div>`;
            const contentAfter = `<div contenteditable="false">[]<br></div>`;
            // Backward
            await testEditor({
                contentBefore,
                stepFunction: async (editor) => {
                    await click("img");
                    deleteBackward(editor);
                },
                contentAfter,
            });
        });
    });
});

test("cropper should not open for external image", async () => {
    onRpc("/html_editor/get_image_info", () => ({
        original: false,
    }));

    await setupEditor(
        `<p>[<img src="https://download.odoocdn.com/icons/website/static/description/icon.png">]</p>`
    );
    const imageCrop = await waitFor('.btn[name="image_crop"]');
    imageCrop.click();

    await waitFor(".o_notification_manager .o_notification", { timeout: 1500 });
    expect("img.o_we_cropper_img").toHaveCount(0);
});

test("Image cropper disappear on backspace", async () => {
    const base64Image =
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAgAAAAIAQMAAAD+wSzIAAAABlBMVEX///+/v7+jQ3Y5AAAADklEQVQI12P4AIX8EAgALgAD/aNpbtEAAAAASUVORK5CYII=";

    // This promise is needed to ensure that the `show` method has completed
    // before destroying the cropper as it sets `isCropperActive` true
    // at the end. In `closeCropper` method `isCropperActive` must be true
    // to close the cropper.
    const cropperReadyPromise = new Promise((resolve) => {
        patchWithCleanup(ImageCrop.prototype, {
            async show(...args) {
                await super.show(...args);
                resolve();
            },
        });
    });
    // Mock backend image RPCs
    onRpc("/html_editor/get_image_info", async () => {
        await delay(50);
        return {
            original: { image_src: base64Image },
        };
    });
    await setupEditor(`<p>[<img src="${base64Image}">]</p>`);
    const cropButton = await waitFor(".o-we-toolbar .btn[name='image_crop']");
    cropButton.click();
    await waitFor(".o_we_crop_widget", { timeout: 1500 });
    expect("img.o_we_cropper_img").toHaveCount(1);
    await cropperReadyPromise;
    press("backspace");
    await waitForNone(".o_we_crop_widget", { timeout: 1500 });
    expect("img.o_we_cropper_img").toHaveCount(0);
});

test("file larger than 3/4 of the max upload size is not uploaded", async () => {
    patchWithCleanup(session, { max_file_upload_size: 4 });
    mockService("notification", { add: (message) => expect.step(message) });
    onRpc("/html_editor/attachment/add_data", () => expect.step("add_data"));
    await makeTestApp();
    // The 4 byte file is 8 bytes in base64, over the 4 byte limit.
    const file = new File(["test"], "test.txt", { type: "text/plain" });
    await getService("upload").uploadFiles([file], {});
    expect.verifySteps([
        "The selected file (4B) is larger than the maximum allowed file size (3B).",
    ]);
});
