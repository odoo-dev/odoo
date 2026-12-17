import { waitForChannels } from "@bus/../tests/bus_test_helpers";
import { Store } from "@mail/core/common/store_plugin";
import {
    SIZES,
    click,
    defineMailModels,
    onRpcAfter,
    onRpcBefore,
    openFormView,
    openListView,
    patchUiSize,
    scroll,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import {
    containsTextInComposer,
    insertTextInComposer,
} from "@mail/../tests/mail_test_helpers_composer";
import {
    advanceTime,
    animationFrame,
    describe,
    expect,
    test,
    waitFor,
    waitForNone,
} from "@odoo/hoot";
import { contains, getService, serverState } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineMailModels();

/** Opens the chatter of a partner. Returns the function that sends it a bus notification. */
async function openChatter(pyEnv, partnerId) {
    await start();
    await openFormView("res.partner", partnerId);
    await waitForChannels([`res.partner_${partnerId}`]);
    return (type, payload) =>
        pyEnv["bus.bus"]._sendone(`res.partner_${partnerId}`, `mail.thread/${type}`, {
            id: partnerId,
            model: "res.partner",
            ...payload,
        });
}

test("chatter shows the changes of other users without losing the composer text", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Kitchen Assembly" });
    const notify = await openChatter(pyEnv, partnerId);
    await click("button:text('Send message')");
    await insertTextInComposer(".o-mail-Composer", "My draft");
    pyEnv["mail.message"].create({
        body: "Answer of a colleague",
        message_type: "comment",
        model: "res.partner",
        res_id: partnerId,
    });
    pyEnv["ir.attachment"].create({
        name: "plan.pdf",
        mimetype: "application/pdf",
        res_id: partnerId,
        res_model: "res.partner",
    });
    pyEnv["mail.followers"].create({
        partner_id: pyEnv["res.partner"].create({ name: "Marc" }),
        res_id: partnerId,
        res_model: "res.partner",
    });
    pyEnv["mail.activity"].create({ res_id: partnerId, res_model: "res.partner" });
    notify("data_changed", {
        request_list: ["activities", "attachments", "followers", "messages"],
    });
    await waitFor(".o-mail-Message-body:text('Answer of a colleague')");
    await waitFor(".o-mail-Chatter-attachFiles sup:text(1)");
    await waitFor(".o-mail-Followers-counter:text(1)");
    await waitFor(".o-mail-Activity");
    await containsTextInComposer(".o-mail-Composer", "My draft");
});

test("chatter shows the comments of other users without fetching them", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Kitchen Assembly" });
    await start();
    // the comments do not exist yet when the server answers the first load
    const answer = Promise.withResolvers();
    onRpcAfter("/mail/store", async (response) => {
        await response;
        expect.step("fetch");
        await answer.promise;
    });
    await openFormView("res.partner", partnerId);
    await waitForChannels([`res.partner_${partnerId}`]);
    await expect.waitForSteps(["fetch"]);
    const receiveComment = (id, body) =>
        pyEnv["bus.bus"]._sendone(`res.partner_${partnerId}`, "mail.thread/new_message", {
            id: partnerId,
            model: "res.partner",
            store_data: {
                "mail.message": [{ body, id, thread: { id: partnerId, model: "res.partner" } }],
            },
        });
    receiveComment(1002, "Second");
    await animationFrame();
    await waitForNone(".o-mail-Message");
    answer.resolve();
    await waitFor(".o-mail-Message-body:text('Second')");
    // its transaction ends after the one of the second comment
    receiveComment(1001, "First");
    await waitFor(".o-mail-Message:count(2)");
    await waitFor(".o-mail-Message:eq(0) .o-mail-Message-body:text('Second')");
    await waitFor(".o-mail-Message:eq(1) .o-mail-Message-body:text('First')");
    expect.verifySteps([]);
});

test("closed chatter does not fetch the changes of its record", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "Kitchen Assembly" });
    const notify = await openChatter(pyEnv, partnerId);
    await waitFor(".o-mail-Chatter");
    onRpcBefore("/mail/store", () => expect.step("fetch"));
    notify("data_changed", { request_list: ["followers"] });
    await expect.waitForSteps(["fetch"]);
    await openListView("res.partner", { arch: "<list><field name='name'/></list>" });
    await waitForNone(".o-mail-Chatter");
    // another tab of the browser still listens to the record
    getService("bus_service").addChannel(`res.partner_${partnerId}`);
    notify("data_changed", { request_list: ["followers", "messages"] });
    await animationFrame();
    await animationFrame();
    expect.verifySteps([]);
});

test("chatter shares who is typing in it", async () => {
    const pyEnv = await startServer();
    const [partnerId, marcId, mitchellId] = pyEnv["res.partner"].create([
        { name: "Kitchen Assembly" },
        { name: "Marc" },
        { name: "Mitchell" },
    ]);
    onRpcBefore("/mail/thread/notify_typing", ({ is_typing, thread_id, thread_model }) =>
        expect.step(`${thread_model}_${thread_id}: ${is_typing}`)
    );
    const notify = await openChatter(pyEnv, partnerId);
    const notifyTyping = (partner_id, is_typing) =>
        notify("typing_status", {
            is_typing,
            partner_id,
            store_data: { "res.partner": pyEnv["res.partner"].read([partner_id], ["name"]) },
        });
    await click("button:text('Send message')");
    await insertTextInComposer(".o-mail-Composer", "Hello");
    await expect.waitForSteps([`res.partner_${partnerId}: true`]);
    // typing of the current user is not shown to themselves
    notifyTyping(serverState.partnerId, true);
    notifyTyping(marcId, true);
    await waitFor(".o-mail-Chatter-typing:text('Marc is typing...')");
    notifyTyping(mitchellId, true);
    await waitFor(".o-mail-Chatter-typing:text('Marc and Mitchell are typing...')");
    notifyTyping(marcId, false);
    await waitFor(".o-mail-Chatter-typing:text('Mitchell is typing...')");
    // the end of the typing of Mitchell never comes
    await advanceTime(Store.OTHER_LONG_TYPING);
    await waitForNone(".o-mail-Chatter-typing");
    await expect.waitForSteps([`res.partner_${partnerId}: false`]);
});

test("chatter counts the new messages that arrive out of view", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const [partnerId, authorId] = pyEnv["res.partner"].create([
        { name: "Kitchen Assembly" },
        { name: "Marc" },
    ]);
    const createMessage = (body) =>
        pyEnv["mail.message"].create({
            author_id: authorId,
            body,
            message_type: "comment",
            model: "res.partner",
            res_id: partnerId,
        });
    for (let i = 0; i < 20; i++) {
        createMessage("Non Empty Body ".repeat(100));
    }
    const notify = await openChatter(pyEnv, partnerId);
    const receiveMessage = (body) => {
        createMessage(body);
        notify("data_changed", { request_list: ["messages"] });
    };
    await waitFor(".o-mail-Message:count(20)");
    // at the present, a new message is seen
    receiveMessage("Seen message");
    await waitFor(".o-mail-Message:count(21)");
    await scroll(".o-mail-Chatter", "bottom");
    await waitFor("[title='Jump to Present']");
    await waitForNone(".o-mail-Thread-newMessageCount");
    receiveMessage("Unseen message 1");
    await waitFor(".o-mail-Thread-newMessageCount:text('1 new message(s)')");
    // the next message arrives while the chatter fetches the previous one
    const fetched = Promise.withResolvers();
    const answer = Promise.withResolvers();
    onRpcAfter("/mail/store", async (response) => {
        await response;
        fetched.resolve();
        await answer.promise;
    });
    receiveMessage("Unseen message 2");
    await fetched.promise;
    receiveMessage("Unseen message 3");
    await animationFrame();
    answer.resolve();
    await waitFor(".o-mail-Thread-newMessageCount:text('3 new message(s)')");
    await contains("[title='Jump to Present']").click();
    await waitForNone("[title='Jump to Present']");
    await waitFor(".o-mail-Message-body:text('Unseen message 3')");
});
