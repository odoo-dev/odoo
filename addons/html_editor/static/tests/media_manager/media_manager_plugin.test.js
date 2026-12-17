import { describe, expect, queryAll, queryAllTexts, test, waitFor, waitForNone } from "@odoo/hoot";
import {
    clickSave,
    contains,
    fields,
    MockServer,
    onRpc,
    serverState,
} from "@web/../tests/web_test_helpers";
import { MediaManagerPlugin } from "@html_editor/backend/media_manager/media_manager_plugin";
import { IMAGE_TYPE, VIDEO_TYPE } from "@html_editor/main/media/media_manager/helpers";
import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { setupEditor } from "../_helpers/editor";
import { expectElementCount } from "../_helpers/ui_expectations";
import { insertText } from "../_helpers/user_actions";
import {
    card,
    defineMediaManagerModels,
    EDITED_PARTNER_ID,
    getCardNames,
    openMediaManagerFromImageToolbar,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    OTHER_PARTNER_ID,
    PARTNER_IMAGES,
    PARTNER_WITH_IMAGE_ID,
    PNG_DATA_URL,
    ResPartner,
    VIDEO_CARD,
    videoCard,
    waitForMediaManager,
} from "./media_manager_test_helpers";

describe.current.tags("desktop");
defineMediaManagerModels();

const NOTES = "[name='comment'] .odoo-editor-editable";

async function clickCard(name) {
    await contains(`${card(name)} .o_kanban_image`).click();
}

/** Add a public image to the database. */
function createImage(values) {
    return MockServer.env["ir.attachment"].create({
        mimetype: "image/png",
        type: "binary",
        public: true,
        local_url: PNG_DATA_URL,
        image_src: PNG_DATA_URL,
        ...values,
    });
}

/** @returns {number[]} the attachments of the images of the notes */
function getInsertedImageIds() {
    return queryAll(`${NOTES} img`).map((img) => parseInt(img.dataset.attachmentId));
}

test("the media manager replaces the media dialog in the backend editors", () => {
    expect(MAIN_PLUGINS).toInclude(MediaManagerPlugin);
    expect(MAIN_PLUGINS).not.toInclude(MediaPlugin);
});

test("the media command opens the media manager on the images of the edited record", async () => {
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    expect(".modal-title").toHaveText("Select a media");
    expect(".o_select_media_dialog").toHaveCount(0);
    expect(getCardNames()).toEqual(PARTNER_IMAGES);
});

test("a new record only shows the public images", async () => {
    const { editor } = await openPartnerForm({ resId: false });
    await openMediaManagerFromPowerbox(editor);
    expect(getCardNames()).toEqual(["banner.png", "logo.png", "link.png"]);
});

test("the media manager follows the record displayed in the form", async () => {
    const form = await openPartnerForm({ resIds: [EDITED_PARTNER_ID, OTHER_PARTNER_ID] });
    await contains(".o_pager_next").click();
    expect(`${NOTES} p`).toHaveText("Other notes");
    await openMediaManagerFromPowerbox(form.editor);
    expect(getCardNames()).toEqual(["banner.png", "logo.png", "other_partner.png", "link.png"]);
});

test("insert the selected images in the notes, then save them", async () => {
    onRpc("res.partner", "web_save", ({ args }) => {
        expect.step("save");
        expect(args[0]).toEqual([EDITED_PARTNER_ID]);
        expect(args[1].comment).toInclude(`data-attachment-id="1"`);
        expect(args[1].comment).toInclude(`data-attachment-id="2"`);
    });
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    expect(".modal .o_select_button").toHaveAttribute("disabled");

    await clickCard("banner.png");
    await clickCard("logo.png");
    await clickCard("partner.jpg");
    await clickCard("partner.jpg"); // unselect
    await contains(".modal .o_select_button").click();
    await waitFor(`${NOTES} img[data-attachment-id='2']`);
    await waitForNone(".modal");
    expect(getInsertedImageIds()).toEqual([1, 2]);
    expect(`${NOTES} img[data-attachment-id='1']`).toHaveAttribute("src", PNG_DATA_URL);

    await clickSave();
    expect.verifySteps(["save"]);
});

test("replace an image from the toolbar: clicking an image replaces it", async () => {
    await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
    await openMediaManagerFromImageToolbar("img[alt='old']");
    expect(".modal .o_select_button").toHaveCount(0, { message: "a single image is selected" });

    await clickCard("logo.png");
    await waitForNone(".modal");
    expect(getInsertedImageIds()).toEqual([2]);
});

test("a private image is inserted with an access token", async () => {
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await clickCard("partner.jpg");
    await clickCard("logo.png");
    await contains(".modal .o_select_button").click();
    await waitForNone(".modal");
    expect(`${NOTES} img[data-attachment-id='3']`).toHaveAttribute(
        "src",
        /\?access_token=token_3$/
    );
    expect(`${NOTES} img[data-attachment-id='2']`).toHaveAttribute("src", PNG_DATA_URL);
});

test("the access tokens of several private images are generated in one call", async () => {
    onRpc("ir.attachment", "generate_access_token", ({ args }) => {
        expect.step(`generate_access_token ${args[0]}`);
    });
    const { editor } = await openPartnerForm();
    const id = createImage({
        name: "second.png",
        public: false,
        res_model: "res.partner",
        res_id: EDITED_PARTNER_ID,
    });
    await openMediaManagerFromPowerbox(editor);
    await clickCard("partner.jpg");
    await clickCard("second.png");
    await contains(".modal .o_select_button").click();
    await waitForNone(".modal");
    expect.verifySteps([`generate_access_token 3,${id}`]);
    expect(`${NOTES} img[data-attachment-id='3']`).toHaveAttribute("src", /token_3$/);
    expect(`${NOTES} img[data-attachment-id='${id}']`).toHaveAttribute(
        "src",
        new RegExp(`token_${id}$`)
    );
});

test("the alternative text of an image is its description, not its file name", async () => {
    const { editor } = await openPartnerForm();
    createImage({ name: "IMG_1234.jpg", description: "A red chair" });
    await openMediaManagerFromPowerbox(editor);
    // the thumbnail of an image uses its description as well
    await clickCard("A red chair");
    await clickCard("logo.png");
    await contains(".modal .o_select_button").click();
    await waitForNone(".modal");
    expect(
        queryAll(`${NOTES} img`)
            .map((img) => img.getAttribute("alt"))
            .sort()
    ).toEqual(["", "A red chair"]);
});

describe("media that cannot be used", () => {
    const BROKEN_IMAGE = "data:image/png;base64,broken";

    test("an image that cannot be loaded does not prevent inserting the others", async () => {
        const { editor } = await openPartnerForm();
        createImage({ name: "broken.png", image_src: BROKEN_IMAGE, local_url: BROKEN_IMAGE });
        await openMediaManagerFromPowerbox(editor);
        await clickCard("broken.png");
        await clickCard("logo.png");
        await contains(".modal .o_select_button").click();
        await waitFor(".o_notification:contains(broken.png)");
        await waitForNone(".modal");
        expect(getInsertedImageIds()).toEqual([2]);
    });

    test("a custom save is not called without any usable media", async () => {
        const { editor } = await openPartnerForm();
        createImage({ name: "broken.png", image_src: BROKEN_IMAGE, local_url: BROKEN_IMAGE });
        editor.shared.media.openMediaDialog({ save: () => expect.step("save") });
        await waitForMediaManager();
        await clickCard("broken.png");
        await waitFor(".o_notification:contains(broken.png)");
        await waitForNone(".modal");
        expect.verifySteps([]);
    });

    test("a custom save only gets the media whose options were not discarded", async () => {
        const { editor } = await openPartnerForm();
        editor.shared.media.openMediaDialog({
            allowedMediaTypes: [IMAGE_TYPE, VIDEO_TYPE],
            multiSelect: true,
            save: (elements, records) => {
                expect.step("save");
                expect(elements.map((el) => el.tagName)).toEqual(["IMG"]);
                expect(records.map((record) => record.id)).toEqual([2]);
            },
        });
        await waitForMediaManager();
        await clickCard("logo.png");
        await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
        await contains(".modal .o_select_button:enabled").click();
        await contains(".o_video_options_dialog .modal-footer .btn-secondary").click();
        await waitForNone(".modal");
        expect.verifySteps(["save"]);
    });

    test("a video whose url does not match its platform is not inserted", async () => {
        const { editor } = await openPartnerForm();
        createImage({
            name: "wrong video",
            mimetype: "video/x-youtube",
            type: "url",
            url: "https://example.com/page",
            local_url: "https://example.com/page",
        });
        await openMediaManagerFromPowerbox(editor);
        await contains(`${VIDEO_CARD}:has([title='wrong video']) .o_kanban_image`).click();
        await contains(".modal .o_select_button:enabled").click();
        await waitFor(".o_notification:contains(wrong video)");
        await waitForNone(".modal");
    });

    test("a webp image of another domain cannot be used in an image field", async () => {
        onRpc("https://example.com/photo.webp", () => {
            throw new TypeError("CORS");
        });
        const { editor } = await openPartnerForm();
        createImage({
            name: "photo.webp",
            mimetype: "image/webp",
            type: "url",
            url: "https://example.com/photo.webp",
            image_src: "https://example.com/photo.webp",
        });
        editor.shared.media.openMediaDialog({
            addFieldImage: true,
            save: () => expect.step("save"),
        });
        await waitForMediaManager();
        await clickCard("photo.webp");
        await waitFor(".o_notification:contains(You can not replace a field by this image)");
        await waitForNone(".modal");
        expect.verifySteps([]);
    });
});

test("the new image keeps the classes and style of the replaced one", async () => {
    await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
    const [oldImg] = queryAll(`${NOTES} img[alt='old']`);
    oldImg.classList.add("rounded", "o_modified_image_to_save");
    oldImg.style.width = "50%";
    await openMediaManagerFromImageToolbar("img[alt='old']");
    await clickCard("logo.png");
    await waitForNone(".modal");
    expect(`${NOTES} img`).toHaveClass("img img-fluid o_we_custom_image rounded");
    expect(`${NOTES} img`).not.toHaveClass("o_modified_image_to_save");
    expect(`${NOTES} img`).toHaveAttribute("style", "width: 50%;");
});

test("the videos are listed when inserting media, not when replacing an image", async () => {
    const { editor } = await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
    await openMediaManagerFromPowerbox(editor);
    expect(VIDEO_CARD).toHaveCount(2);
    await contains(".modal .btn-close").click();

    await openMediaManagerFromImageToolbar("img[alt='old']");
    expect(VIDEO_CARD).toHaveCount(0);
});

describe("videos of the html field", () => {
    const SIDE_PANEL = ".modal .media-manager-side-panel";

    /** @param {string} options the options of the html field */
    async function openMediaManagerWithOptions(options) {
        const { editor } = await openPartnerForm({
            arch: /* xml */ `
                <form>
                    <field name="comment" widget="html" options="${options}"/>
                </form>`,
        });
        await openMediaManagerFromPowerbox(editor);
        return editor;
    }

    function expectVideos() {
        expect(VIDEO_CARD).toHaveCount(2);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveCount(1);
    }

    function expectNoVideo() {
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
        expect(`${SIDE_PANEL} .btn-import-url`).toHaveCount(1);
        expect(VIDEO_CARD).toHaveCount(0);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveCount(0);
    }

    test("no video with 'allowVideo' = false", async () => {
        await openMediaManagerWithOptions("{'allowVideo': False}");
        expectNoVideo();
    });

    test("only videos with 'allowImage' = false", async () => {
        // the "/media" command is not available without the images
        const { editor } = await openPartnerForm({
            arch: /* xml */ `
                <form>
                    <field name="comment" widget="html" options="{'allowImage': False}"/>
                </form>`,
        });
        editor.shared.media.openMediaDialog();
        await waitForMediaManager();
        expect(getCardNames()).toEqual([]);
        expectVideos();
    });

    test("no video in a sanitized field without the embedded components", async () => {
        // the videos would be removed by the sanitization
        ResPartner._fields.comment = fields.Html({ sanitize: true });
        await openMediaManagerWithOptions("{'embedded_components': False}");
        expectNoVideo();
    });

    test("no video in a field sanitized without sanitizing its tags", async () => {
        // e.g. `sanitize='email_outgoing'`: the iframes are removed anyway
        ResPartner._fields.comment = fields.Html({ sanitize: true, sanitize_tags: false });
        await openMediaManagerWithOptions("{'embedded_components': False}");
        expectNoVideo();
    });

    test("videos in a sanitized field without the embedded components with 'allowVideo' = true", async () => {
        ResPartner._fields.comment = fields.Html({ sanitize_tags: true });
        await openMediaManagerWithOptions("{'embedded_components': False, 'allowVideo': True}");
        expectVideos();
    });

    test("videos when the code view is enabled", async () => {
        serverState.debug = "1";
        const editor = await openMediaManagerWithOptions("{'codeview': True}");
        expect(editor.getResource("user_commands").map((command) => command.id)).toInclude(
            "codeview"
        );
        expectVideos();
    });
});

test("closing the media manager inserts nothing", async () => {
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await clickCard("banner.png");
    await contains(".modal .btn-close").click();
    expect(".modal").toHaveCount(0);
    expect(`${NOTES} img`).toHaveCount(0);
});

test("the media command is not available in a label", async () => {
    const { editor } = await setupEditor("<p><label>a[]</label></p>");
    await insertText(editor, "/");
    await expectElementCount(".o-we-powerbox", 1);
    expect(queryAllTexts(".o-we-powerbox .o-we-command-name")).not.toInclude("Media");
});

test("the media command is not proposed for the icons, which the media manager does not have", async () => {
    const { editor } = await openPartnerForm();
    const { keywords } = editor
        .getResource("powerbox_items")
        .find(({ commandId }) => commandId === "insertMedia");
    expect(keywords.map(String)).toEqual(["Images", "Videos", "Documents"]);
});

test("the command of the old media dialog still offers the icons", async () => {
    const { plugins } = await setupEditor("<p>[]</p>", {
        config: { includePlugins: [MediaPlugin], excludePlugins: [MediaManagerPlugin] },
    });
    const { resources } = plugins.get("media");
    const command = resources.user_commands.find(({ id }) => id === "insertMedia");
    expect(command.description.toString()).toMatch(/icon/);
    expect(resources.powerbox_items.keywords.map(String)).toInclude("Icons");
});
