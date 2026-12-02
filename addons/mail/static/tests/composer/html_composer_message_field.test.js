import { getContent, setSelection } from "@html_editor/../tests/_helpers/selection";
import { insertText } from "@html_editor/../tests/_helpers/user_actions";
import {
    card,
    defineMediaManagerViews,
    getMediaManagerViews,
    MediaTag,
    PNG_DATA_URL,
    waitForMediaManager,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";
import { HtmlComposerMessageField } from "@mail/views/web/fields/html_composer_message_field/html_composer_message_field";
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import {
    press,
    queryAllTexts,
    queryOne,
    setInputFiles,
    waitFor,
    waitForNone,
} from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import {
    contains,
    defineModels,
    defineParams,
    getService,
    makeMockServer,
    MockServer,
    mockService,
    mountView,
    onRpc,
    serverState,
} from "@web/../tests/web_test_helpers";
import { patch } from "@web/core/utils/patch";
import {
    click,
    contains as mailContains,
    hover,
    mailModels,
    onRpcBefore,
    openFormView,
    openView,
    registerArchs,
    start,
    startServer,
} from "../mail_test_helpers";
import { htmlInsertText } from "../mail_test_helpers_html";

// Need this hack to use the arch in mountView(...)
mailModels.MailComposeMessage._views = {};

class IrAttachment extends mailModels.IrAttachment {
    _views = getMediaManagerViews();
}

defineMediaManagerViews();
defineParams({ suite: "mail" }, "replace");
defineModels({ ...mailModels, IrAttachment, MediaTag });

/** The upload route of the editor, creating the attachment on the server. */
function mockUploadRoute() {
    onRpc("/html_editor/attachment/add_data", async (request) => {
        const { params } = await request.json();
        const id = MockServer.env["ir.attachment"].create({
            name: params.name,
            mimetype: "image/jpeg",
            type: "binary",
            res_model: params.res_model,
            // -1 for a new composer, as the server does
            res_id: params.res_id,
            local_url: PNG_DATA_URL,
            image_src: PNG_DATA_URL,
        });
        expect.step(`upload ${params.name}`);
        return MockServer.env["ir.attachment"].read([id], ["name", "mimetype", "image_src"])[0];
    });
}

/** Upload an image in the opened media manager, then insert it. */
async function uploadAndInsertImage(name) {
    await waitForMediaManager();
    await contains(".modal .media-manager-side-panel button:contains(Upload)").click();
    await setInputFiles([new File(["x"], name, { type: "image/jpeg" })]);
    await contains(`${card(name)} .o_kanban_image`).click();
    await contains(".modal .o_select_button:enabled").click();
    await waitForNone(".modal .media-manager-kanban-view");
}

let htmlEditor;
beforeEach(() => {
    patch(HtmlComposerMessageField.prototype, {
        onEditorLoad(editor) {
            htmlEditor = editor;
            return super.onEditorLoad(...arguments);
        },
    });
});

test("media dialog: upload", async function () {
    const { env } = await makeMockServer();
    const resId = env["mail.compose.message"].create({
        display_name: "Some Composer",
        body: "Hello",
        attachment_ids: [],
    });

    mockUploadRoute();
    onRpc("web_save", ({ args }) => {
        expect.step("web_save");
        const createVals = args[1];
        expect(createVals.attachment_ids[0][0]).toBe(4); // link command
        expect(env["ir.attachment"].browse(createVals.attachment_ids[0][1])[0].name).toBe(
            "test.jpg"
        );
    });
    onRpc("ir.attachment", "generate_access_token", () => ["129a52e1-6bf2-470a-830e-8e368b022e13"]);
    await mountView({
        type: "form",
        resId,
        resModel: "mail.compose.message",
        arch: `
        <form>
            <field name="body" type="html" widget="html_composer_message"/>
            <field name="attachment_ids" widget="many2many_binary"/>
        </form>`,
    });

    const anchorNode = queryOne(".odoo-editor-editable div.o-paragraph");
    setSelection({ anchorNode, anchorOffset: 0 });

    // Open media dialog
    await animationFrame();
    await insertText(htmlEditor, "/image");
    await press("Enter");

    // upload test
    await waitForMediaManager();
    expect(".modal-title").toHaveText("Select a media");
    expect("[name='attachment_ids'] .o_attachment[title='test.jpg']").toHaveCount(0);
    await uploadAndInsertImage("test.jpg");
    expect.verifySteps(["upload test.jpg"]);
    await waitFor("[name='attachment_ids'] .o_attachment[title='test.jpg']:count(1)");

    await contains(".o_form_button_save").click();
    await expect.waitForSteps(["web_save"]);
});

test("mention a partner", async () => {
    onRpc("res.partner", "get_mention_suggestions", ({ kwargs }) => {
        expect.step(`get_mention_suggestions: ${kwargs.search}`);
    });
    const pyEnv = await startServer();
    registerArchs({
        "mail.compose.message,false,form": `
        <form>
            <field name="body" type="html" widget="html_composer_message"/>
        </form>`,
    });
    const composerId = pyEnv["mail.compose.message"].create({
        subject: "Greetings",
        body: "<p><br></p>",
        model: "res.partner",
    });
    await start();
    await openView({
        res_model: "mail.compose.message",
        res_id: composerId,
        views: [["mail.compose.message,false,form", "form"]],
    });
    const editable = queryOne(`.odoo-editor-editable`);
    setSelection({ anchorNode: editable.firstChild, anchorOffset: 0 });
    await htmlInsertText(htmlEditor, "@");
    await expect.waitForSteps(["get_mention_suggestions: "]);
    await htmlInsertText(htmlEditor, "a");
    await expect.waitForSteps(["get_mention_suggestions: a"]);
    await waitFor(".overlay .o-mail-NavigableList .o-mail-NavigableList-item:count(1)");
    expect(queryAllTexts(".overlay .o-mail-NavigableList .o-mail-NavigableList-item")).toEqual([
        "Mitchell Admin",
    ]);

    await press("enter");
    await animationFrame();
    expect(getContent(editable)).toBe(
        `<p>\uFEFF<a href="/odoo/res.partner/${serverState.partnerId}" class="o_mail_redirect" data-oe-id="${serverState.partnerId}" data-oe-model="res.partner" target="_blank" contenteditable="false">@Mitchell Admin</a>\uFEFF&nbsp;[]</p>`
    );
});

test("send the canned responses inserted", async () => {
    onRpc("mail.compose.message", "action_send_mail", ({ kwargs }) => {
        expect.step(`action_send_mail: ${kwargs.context.canned_response_ids}`);
        return { type: "ir.actions.act_window_close" };
    });
    mailModels.MailComposeMessage._views = {
        "form,false": `
        <form js_class="mail_composer_form">
            <field name="body" type="html" widget="html_composer_message"/>
            <footer>
                <button string="Log" name="action_send_mail" type="object" class="o_mail_send"/>
            </footer>
        </form>`,
    };
    const pyEnv = await startServer();
    const cannedResponseId = pyEnv["mail.canned.response"].create({
        source: "hello",
        substitution: "Hello, how may I help you?",
    });
    const composerId = pyEnv["mail.compose.message"].create({
        body: "<p><br></p>",
        model: "res.partner",
        res_ids: JSON.stringify([serverState.partnerId]),
    });
    await start();
    await getService("action").doAction({
        res_id: composerId,
        res_model: "mail.compose.message",
        target: "new",
        type: "ir.actions.act_window",
        views: [[false, "form"]],
    });
    await waitFor(".modal .odoo-editor-editable");
    const editable = queryOne(".modal .odoo-editor-editable");
    setSelection({ anchorNode: editable.firstChild, anchorOffset: 0 });
    await htmlInsertText(htmlEditor, "::");
    await click(".o-mail-NavigableList-item:text('hello Hello, how may I help you?')");
    await mailContains(".modal .odoo-editor-editable:contains('Hello, how may I help you?')");
    await click(".modal .o_mail_send");
    await expect.waitForSteps([`action_send_mail: ${cannedResponseId}`]);
});

describe("Remove attachments", () => {
    beforeEach(() => {
        mailModels.MailComposeMessage._views = {
            "form,false": `
            <form js_class="mail_composer_form">
                <field name="body" type="html" widget="html_composer_message"/>
                <field name="attachment_ids" widget="mail_composer_attachment_list"/>
            </form>`,
        };
    });

    test("should remove file from html editor if removed from attachment list", async () => {
        mockService("uploadLocalFiles", {
            async upload() {
                expect.step("File Uploaded");
                return [{ id: 1, name: "file.txt", public: true, checksum: "123" }];
            },
        });
        await start();
        await openFormView("res.partner", serverState.partnerId);
        await click("button:text('Log note')");
        await click("button[title='Open Full Composer']");
        await waitFor(".modal .odoo-editor-editable");
        const anchorNode = queryOne(".modal .odoo-editor-editable div.o-paragraph");
        setSelection({ anchorNode, anchorOffset: 0 });
        await insertText(htmlEditor, "/file");
        await press("Enter");
        await expect.waitForSteps(["File Uploaded"]);
        await waitFor("[name='attachment_ids'] a:contains('file.txt')");
        await waitFor(".modal .odoo-editor-editable .o_file_box:has(a:contains('file.txt'))");
        await click("[name='attachment_ids'] button:has(i[data-icon='close'])");
        await waitForNone("[name='attachment_ids'] a:contains('file.txt')");
        await waitForNone(".modal .odoo-editor-editable .o_file_box:has(a:contains('file.txt'))");
    });

    test("should remove image from html editor if removed from attachment list", async () => {
        mockUploadRoute();
        onRpc("ir.attachment", "generate_access_token", () => [
            "129a52e1-6bf2-470a-830e-8e368b022e13",
        ]);

        await start();
        await openFormView("res.partner", serverState.partnerId);
        await click("button:text('Log note')");
        await click("button[title='Open Full Composer']");
        await waitFor(".modal .odoo-editor-editable");
        const anchorNode = queryOne(".modal .odoo-editor-editable div.o-paragraph");
        setSelection({ anchorNode, anchorOffset: 0 });
        await insertText(htmlEditor, "/image");
        await press("Enter");
        await uploadAndInsertImage("test.jpg");
        expect.verifySteps(["upload test.jpg"]);
        await waitFor("[name='attachment_ids'] a:contains('test.jpg')");
        await waitFor(".modal .odoo-editor-editable img[data-attachment-id]");
        await click("[name='attachment_ids'] button:has(i[data-icon='close'])");
        await waitForNone("[name='attachment_ids'] a:contains('test.jpg')");
        await waitForNone(".modal .odoo-editor-editable img[data-attachment-id]");
    });
});

test("wait for attachments to be uploaded before sending message", async function () {
    const uploadRelease = Promise.withResolvers();
    const mailSent = Promise.withResolvers();
    onRpcBefore("/mail/attachment/upload", async () => {
        expect.step("upload");
        await uploadRelease.promise;
    });
    onRpc("mail.compose.message", "web_save", ({ args }) => {
        expect.step("web_save");
        expect(args[1].attachment_ids).toHaveLength(1);
    });
    onRpc("action_send_mail", () => {
        expect.step("action_send_mail");
        mailSent.resolve();
        return { type: "ir.actions.act_window_close" };
    });

    const pyEnv = await startServer();
    const resId = pyEnv["mail.compose.message"].create({
        display_name: "Some Composer",
        body: "Hello World!",
        attachment_ids: [],
        model: "res.partner",
        res_ids: JSON.stringify([serverState.partnerId]),
    });
    const arch = `
        <form>
            <field name="model" invisible="1"/>
            <field name="res_ids" invisible="1"/>
            <field name="body" type="html"/>
            <button string="Send" name="action_send_mail" type="object" class="o_mail_send"/>
            <field name="attachment_ids" widget="mail_composer_attachment_selector"/>
        </form>
    `;
    await start();
    await openFormView("mail.compose.message", resId, { arch });

    const file = new File(["test"], "fake_file.txt", { type: "text/plain" });
    await click(".o_field_mail_composer_attachment_selector button");
    await setInputFiles([file]);
    await expect.waitForSteps(["upload"]);

    await click(".o_mail_send");
    await animationFrame();
    expect.verifySteps([]);

    uploadRelease.resolve();
    await mailSent.promise;
    expect.verifySteps(["web_save", "action_send_mail"]);
});

describe("Full composer focus", () => {
    beforeEach(() => {
        mailModels.MailComposeMessage._views = {
            "form,false": `
            <form js_class="mail_composer_form" disable_autofocus="1">
                <field name="composition_comment_option" invisible="1"/>
                <field name="partner_ids" widget="many2many_tags_email"
                    context="{'forward_mode': composition_comment_option == 'forward'}"/>
                <field name="body" type="html" widget="html_composer_message"/>
            </form>`,
        };
    });

    test("should focus the body when expanding the chatter composer", async () => {
        await start();
        await openFormView("res.partner", serverState.partnerId);
        await click("button", { text: "Send message" });
        await click("button[title='Open Full Composer']");
        await waitFor("[name='body'] .odoo-editor-editable");
        expect("[name='body'] .odoo-editor-editable").toBeFocused();
    });

    test.tags("desktop");
    test("should focus the recipients when forwarding a message", async () => {
        const pyEnv = await startServer();
        pyEnv["mail.message"].create({
            body: "Forward me",
            message_type: "comment",
            model: "res.partner",
            res_id: serverState.partnerId,
        });
        await start();
        await openFormView("res.partner", serverState.partnerId);
        await hover(".o-mail-Message");
        await click(".o-mail-Message [title='Expand']");
        await click(".o-dropdown-item:contains('Forward')");
        await waitFor("[name='body'] .odoo-editor-editable");
        expect("[name='partner_ids'] input").toBeFocused();
    });
});
