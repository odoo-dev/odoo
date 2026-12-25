import {
    SIZES,
    click,
    defineMailModels,
    editInput,
    insertText,
    listenStoreFetch,
    openFormView,
    patchUiSize,
    scroll,
    start,
    startServer,
    waitStoreFetch,
    triggerHotkey,
} from "@mail/../tests/mail_test_helpers";
import { insertTextInComposer } from "@mail/../tests/mail_test_helpers_composer";
import { describe, test, waitFor, waitForNone } from "@odoo/hoot";
import { mockDate } from "@odoo/hoot-mock";
import { contains, serverState } from "@web/../tests/web_test_helpers";

import { HIGHLIGHT_CLASS } from "@mail/core/common/message_search_plugin";

describe.current.tags("desktop");
defineMailModels();

test("Chatter should display search icon", async () => {
    const pyEnv = await startServer();
    patchUiSize({ size: SIZES.XXL });
    await start();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    await openFormView("res.partner", partnerId);
    await waitFor("[title='Search Messages']:count(1)");
});

test("Click on the search icon should open the search form", async () => {
    const pyEnv = await startServer();
    patchUiSize({ size: SIZES.XXL });
    await start();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    await openFormView("res.partner", partnerId);
    await contains("[title='Search Messages']:count(1)").click();
    await waitFor(".o-mail-SearchMessageInput:count(1)");
    await waitFor(".o-mail-SearchInput input:count(1)");
});

test("Search in chatter", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    pyEnv["mail.message"].create({
        body: "not empty",
        model: "res.partner",
        res_id: partnerId,
    });
    await start();
    await openFormView("res.partner", partnerId);
    await click("[title='Search Messages']");
    await waitFor(".o-mail-SearchMessageInput .o-mail-SearchInput input:count(1)");
    await editInput(document.body, ".o-mail-SearchInput input", "empty");
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(1)");
    await click(".o-mail-MessageCard-jump");
    await waitFor(
        ".o-mail-Message.o-highlighted .o-mail-Message-content:text('not empty'):count(1)"
    );
});

test("Jump to a message posted by another user before my own note", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    const bobPartnerId = pyEnv["res.partner"].create({ name: "Bob" });
    pyEnv["mail.message"].create({
        body: "first message",
        model: "res.partner",
        res_id: partnerId,
    });
    await start();
    await openFormView("res.partner", partnerId);
    await waitFor(".o-mail-Message-content:text('first message'):count(1)");
    pyEnv["mail.message"].create({
        author_id: bobPartnerId,
        body: "hidden needle",
        message_type: "comment",
        model: "res.partner",
        res_id: partnerId,
    });
    await click("button:text('Log note')");
    await insertTextInComposer(".o-mail-Composer", "my own note");
    await click(".o-mail-Composer button:enabled:text('Log')");
    await waitFor(".o-mail-Message-content:text('my own note'):count(1)");
    await waitFor(".o-mail-Message-content:text('hidden needle'):count(1)");
    await click("[title='Search Messages']");
    await insertText(".o-mail-SearchInput input", "needle");
    await click(".o-mail-SearchMessageResult .o-mail-MessageCard-jump");
    await waitFor(
        ".o-mail-Message.o-highlighted .o-mail-Message-content:text('hidden needle'):count(1)"
    );
});

test("Posting after jumping to a searched message loads the newest messages", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    const messageIds = [];
    for (let i = 0; i < 100; i++) {
        messageIds.push(
            pyEnv["mail.message"].create({
                body: i === 10 ? "needle" : `Message ${i}`,
                message_type: "comment",
                model: "res.partner",
                res_id: partnerId,
            })
        );
    }
    listenStoreFetch("/mail/thread/messages", { logParams: ["/mail/thread/messages"] });
    await start();
    await openFormView("res.partner", partnerId);
    await waitFor(".o-mail-Message-content:text('Message 99'):count(1)");
    await click("[title='Search Messages']");
    await insertText(".o-mail-SearchInput input", "needle");
    await click(".o-mail-SearchMessageResult .o-mail-MessageCard-jump");
    await waitFor(".o-mail-Message.o-highlighted .o-mail-Message-content:text('needle'):count(1)");
    await waitForNone(".o-mail-Message-content:text('Message 99')");
    const threadParams = { thread_id: partnerId, thread_model: "res.partner" };
    await waitStoreFetch([
        ["/mail/thread/messages", { ...threadParams, fetch_params: { limit: 30 } }],
        [
            "/mail/thread/messages",
            {
                ...threadParams,
                fetch_params: { search_term: "needle", before: false, limit: 31 },
            },
        ],
        [
            "/mail/thread/messages",
            { ...threadParams, fetch_params: { limit: 60, around: messageIds[10] } },
        ],
    ]);
    await click("button:text('Log note')");
    await insertTextInComposer(".o-mail-Composer", "my own note");
    await click(".o-mail-Composer button:enabled:text('Log')");
    await waitFor(".o-mail-Thread .o-mail-Message:count(30)");
    await waitFor(
        ".o-mail-Thread .o-mail-Message:eq(0) .o-mail-Message-content:text('my own note'):count(1)"
    );
    await waitFor(
        ".o-mail-Thread .o-mail-Message:eq(1) .o-mail-Message-content:text('Message 99'):count(1)"
    );
    // The jump to the present waits for the fetch of new messages started by the post.
    const [ownMessageId] = pyEnv["mail.message"].search([["body", "ilike", "my own note"]]);
    await waitStoreFetch([
        [
            "/mail/thread/messages",
            {
                ...threadParams,
                fetch_params: { limit: 30, after: messageIds[40], exclude_ids: [ownMessageId] },
            },
        ],
        ["/mail/thread/messages", { ...threadParams, fetch_params: { limit: 30 } }],
    ]);
});

test("Close button should close the search panel", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    pyEnv["mail.message"].create({
        body: "not empty",
        model: "res.partner",
        res_id: partnerId,
    });
    await start();
    await openFormView("res.partner", partnerId);
    await click(".o-mail-Chatter-topbar [title='Search Messages']");
    await insertText(".o-mail-SearchInput input", "empty");
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(1)");
    await click(".o-mail-SearchMessageInput [title='Close']");
    await waitForNone(".o-mail-SearchMessageInput");
});

test("Closing the search should reset it", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    pyEnv["mail.message"].create({
        body: "not empty",
        model: "res.partner",
        res_id: partnerId,
    });
    await start();
    await openFormView("res.partner", partnerId);
    await contains(".o-mail-Chatter-topbar button[title='Search Messages']:count(1)").click();
    await insertText(".o-mail-SearchInput input", "empty");
    triggerHotkey("Enter");
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(1)");
    await click(".o-mail-SearchMessageInput [title='Close']");
    await waitForNone(".o-mail-SearchInput input");
    await waitForNone(".o-mail-SearchMessageResult .o-mail-Message");
});

test("opening search in chatter hides files and pinned messages panels", async () => {
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    pyEnv["mail.message"].create({
        body: "Pinned message",
        model: "res.partner",
        pinned_at: "2025-01-01 00:00:00",
        res_id: partnerId,
    });
    pyEnv["ir.attachment"].create({
        mimetype: "text/plain",
        name: "A.txt",
        res_id: partnerId,
        res_model: "res.partner",
    });
    await start();
    await openFormView("res.partner", partnerId);
    await contains("button[aria-label='Attach files']:text('1'):count(1)").click();
    await waitFor(".o-mail-AttachmentBox:count(1)");
    await contains("[title='Search Messages']:count(1)").click();
    await waitFor(".o-mail-SearchMessageInput:count(1)");
    await waitForNone(".o-mail-AttachmentBox");
    await waitFor("button[title='Attach files']:enabled:text('1'):count(1)");
    await contains("button[title='Pinned Messages']:enabled:count(1)").click();
    await waitFor(".o-mail-pinnedMessages:count(1)");
    await contains("[title='Search Messages']:count(1)").click();
    await waitFor(".o-mail-SearchMessageInput:count(1)");
    await waitForNone(".o-mail-pinnedMessages");
});

test("Search in chatter should be hightligted", async () => {
    mockDate("2024-10-20 10:00:00");
    patchUiSize({ size: SIZES.XXL });
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    pyEnv["mail.message"].create({
        body: "not empty",
        model: "res.partner",
        res_id: partnerId,
    });
    pyEnv["mail.scheduled.message"].create({
        subject: "empty subject",
        body: "<p>scheduled empty body</p>",
        model: "res.partner",
        res_id: partnerId,
        scheduled_date: "2024-10-20 14:00:00",
    });
    await start();
    await openFormView("res.partner", partnerId);
    await contains("[title='Search Messages']:count(1)").click();
    await insertText(".o-mail-SearchInput input", "empty");
    await waitFor(`.o-mail-SearchMessageResult .o-mail-Message .${HIGHLIGHT_CLASS}:count(1)`);
    await waitFor(`.o-mail-Scheduled-Message .${HIGHLIGHT_CLASS}:count(2)`);
    await waitFor(`.${HIGHLIGHT_CLASS}:count(3)`);
});

test("Scrolling bottom in non-aside chatter should load more searched message", async () => {
    patchUiSize({ size: SIZES.LG }); // non-aside
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
    for (let i = 0; i < 60; i++) {
        pyEnv["mail.message"].create({
            author_id: serverState.partnerId,
            body: "This is a message",
            attachment_ids: [],
            message_type: "comment",
            model: "res.partner",
            res_id: partnerId,
        });
    }
    await start();
    await openFormView("res.partner", partnerId);
    await contains("[title='Search Messages']:count(1)").click();
    await insertText(".o-mail-SearchInput input", "message");
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(30)");
    await scroll(".o_content", "bottom");
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(60)");
});

test("Switching chatter filters after empty result should show messages", async () => {
    const pyEnv = await startServer();
    pyEnv["mail.message"].create([
        {
            body: "not empty",
            message_type: "comment",
            model: "res.partner",
            res_id: serverState.partnerId,
            subtype_id: pyEnv["mail.message.subtype"].search([
                ["subtype_xmlid", "=", "mail.mt_comment"],
            ])[0],
        },
        {
            body: "internal search note",
            message_type: "comment",
            model: "res.partner",
            res_id: serverState.partnerId,
            subtype_id: pyEnv["mail.message.subtype"].search([
                ["subtype_xmlid", "=", "mail.mt_note"],
            ])[0],
        },
    ]);
    await start();
    await openFormView("res.partner", serverState.partnerId);
    await contains("[title='Search Messages']:count(1)").click();
    await contains("[title='Filter Messages']:count(1)").click();
    await contains(".o-dropdown-item:text('Notes'):count(1)").click();
    await waitFor(
        ".o-mail-SearchMessageResult .o-mail-Message-content:text('internal search note'):count(1)"
    );
    await contains("[title='Filter Messages']:count(1)").click();
    await contains(".o-dropdown-item:text('Changes'):count(1)").click();
    await waitFor(".o-mail-MessageCardList:text('No messages found'):count(1)");
    await contains("[title='Filter Messages']:count(1)").click();
    await contains(".o-dropdown-item:text('Messages'):count(1)").click();
    await waitFor(".o-mail-SearchMessageResult .o-mail-Message-content:text('not empty'):count(1)");
});

describe("date filter", () => {
    /** Opens the search of a record with one message on each given date. */
    async function openDateFilter(dates) {
        mockDate("2024-10-20 10:00:00", +0);
        patchUiSize({ size: SIZES.XXL });
        const pyEnv = await startServer();
        const partnerId = pyEnv["res.partner"].create({ name: "John Doe" });
        pyEnv["mail.message"].create(
            dates.map((date) => ({
                body: `Sent on ${date}`,
                date,
                message_type: "comment",
                model: "res.partner",
                res_id: partnerId,
            }))
        );
        await start();
        await openFormView("res.partner", partnerId);
        await contains("[title='Search Messages']:count(1)").click();
        await contains("[title='Filter by Date']:count(1)").click();
        await waitFor(".o_datetime_picker:count(1)");
        return { partnerId, pyEnv };
    }

    /** @param {number} day of the month shown by the picker */
    async function selectDay(day) {
        await contains(`.o_date_item_cell:not(.o_out_of_range):text('${day}'):count(1)`).click();
    }

    test("Filter on a range keeps the messages of the first to the last day", async () => {
        await openDateFilter([
            "2024-09-30 23:59:59",
            "2024-10-01 00:00:00",
            "2024-10-03 09:10:00",
            "2024-10-06 23:59:59",
            "2024-10-07 00:00:00",
        ]);
        await selectDay(1);
        await selectDay(6);
        await contains(".o-mail-MessageSearchDatePicker-buttons button:text('Apply')").click();
        await waitForNone(".o_datetime_picker");
        await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(3)");
        await waitFor(".o-mail-Message-content:text('Sent on 2024-10-01 00:00:00'):count(1)");
        await waitFor(".o-mail-Message-content:text('Sent on 2024-10-03 09:10:00'):count(1)");
        await waitFor(".o-mail-Message-content:text('Sent on 2024-10-06 23:59:59'):count(1)");
        await waitFor(".o-mail-SearchMessageResult .o-mail-DateSection:count(3)");
        await waitFor(".o-mail-SearchMessageResult .o-mail-DateSection:text('Oct 3, 2024')");
        await contains("[title='Remove Date Filter']:count(1)").click();
        await waitFor(".o-mail-Thread .o-mail-Message:count(5)");
        await waitForNone(".o-mail-MessageSearchDateRange");
        await waitFor(".o-mail-SearchMessageInput:count(1)");
    });

    test("Filter on a single day", async () => {
        await openDateFilter(["2024-10-02 12:00:00", "2024-10-03 09:10:00", "2024-10-04 12:00:00"]);
        await contains(".o_toggle_range:text('Date')").click();
        await selectDay(3);
        await contains(".o-mail-MessageSearchDatePicker-buttons button:text('Apply')").click();
        await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(1)");
        await waitFor(".o-mail-Message-content:text('Sent on 2024-10-03 09:10:00'):count(1)");
    });

    test("Date filter combines with the search term", async () => {
        const { partnerId, pyEnv } = await openDateFilter([
            "2024-10-02 12:00:00",
            "2024-10-19 12:00:00",
        ]);
        pyEnv["mail.message"].create({
            body: "needle",
            date: "2024-10-03 12:00:00",
            message_type: "comment",
            model: "res.partner",
            res_id: partnerId,
        });
        await selectDay(1);
        await selectDay(6);
        await contains(".o-mail-MessageSearchDatePicker-buttons button:text('Apply')").click();
        await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(2)");
        await insertText(".o-mail-SearchInput input", "needle");
        await waitFor(".o-mail-SearchMessageResult .o-mail-Message:count(1)");
        await waitFor(".o-mail-SearchMessageResult .o-mail-Message-content:text('needle')");
    });

    test("Closing the picker with Escape keeps the search open and the messages unfiltered", async () => {
        await openDateFilter(["2024-10-02 12:00:00", "2024-10-19 12:00:00"]);
        await selectDay(1);
        triggerHotkey("Escape");
        await waitForNone(".o_datetime_picker");
        await waitFor(".o-mail-SearchMessageInput:count(1)");
        await waitFor(".o-mail-Thread .o-mail-Message:count(2)");
        await waitForNone(".o-mail-MessageSearchDateRange");
    });
});
