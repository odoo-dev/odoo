import { onWillStart } from "@odoo/owl";
import { CalendarEventQuickCreateFormViewDialog } from "@calendar/views/calendar_form/calendar_event_quick_create";
import { findDatetimes } from "@calendar/core/web/message_datetime/message_datetime_parser";
import { Message } from "@mail/core/common/message";
import { isBlock } from "@html_editor/utils/blocks";

import { serializeDate, serializeDateTime } from "@web/core/l10n/dates";
import { localization } from "@web/core/l10n/localization";
import { _t, loadLanguages } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";

/** Days are read in every installed language: "vendredi" is a day for an English reader too. */
let localesPromise;

function loadLocales(orm) {
    localesPromise ??= loadLanguages(orm)
        .catch(() => [])
        .then((languages) => {
            const codes = [user.lang, ...languages.map(([code]) => code), "en"].filter(Boolean);
            // "fr_BE", "sr@latin", "sr@Cyrl" are "fr-BE", "sr-Latn", "sr-Cyrl" for the browser
            const toLocale = (code) =>
                code.replace("_", "-").replace("@latin", "-Latn").replace("@", "-");
            return [...new Set(codes.map(toLocale))];
        });
    return localesPromise;
}

/** Text never read as a date: links (mentions included), code, quoted history... */
const EXCLUDED_SELECTOR =
    "a, button, blockquote, code, pre, script, style, [data-embedded], [data-o-mail-quote], " +
    ".o-discuss-readonly-mention, .o-mail-Message-edited";

/** The slot in the author's timezone, fetched unless loaded when the message was rendered. */
async function authorSlot(message, { start, stop, allDay }) {
    if (!allDay && message.author_id) {
        await message.store["res.partner"].getOrFetch(message.author_id.id, ["tz"]);
    }
    const toAuthorZone = (date) => date?.setZone(authorZone(message), { keepLocalTime: true });
    return { start: toAuthorZone(start), stop: toAuthorZone(stop), allDay };
}

/** The author's timezone if loaded else the reader's. */
function authorZone(message) {
    const tz = message.author_id?.tz;
    return tz && luxon.Info.isValidIANAZone(tz) ? tz : luxon.DateTime.local().zoneName;
}

/** Inline formatting stays in one run; blocks and excluded elements end it. */
function collectTextRuns(node, runs = [[]]) {
    for (const child of node.childNodes) {
        if (child.nodeType === Node.TEXT_NODE) {
            runs.at(-1).push(child);
        } else if (child.matches?.(EXCLUDED_SELECTOR)) {
            runs.push([]);
        } else if (isBlock(child) || child.matches?.("br, tfoot")) {
            runs.push([]);
            collectTextRuns(child, runs);
            runs.push([]);
        } else {
            collectTextRuns(child, runs);
        }
    }
    return runs;
}

async function openEventDialog(env, message, { start, stop, allDay }) {
    if (!stop && !allDay) {
        // the server defaults the stop on now, not on the start
        const hours = await env.services.orm.call("calendar.event", "get_default_duration");
        stop = start.plus({ minutes: Math.round(hours * 60) });
    }
    // a day written without a time is an all day event, with dates as in the calendar
    const serialize = allDay ? serializeDate : serializeDateTime;
    const thread = message.thread;
    const isRecord = thread.model !== "discuss.channel";
    // checks the recipients of a posted message, not those of an incoming email
    const recipients = message.message_type === "comment" ? message.partner_ids : [];
    const partnerIds = [user.partnerId, message.author_id?.id, ...recipients.map(({ id }) => id)];
    env.services.dialog.add(CalendarEventQuickCreateFormViewDialog, {
        resModel: "calendar.event",
        title: _t("New Event"),
        size: "md",
        context: {
            form_view_ref: "calendar.view_calendar_event_form_quick_create",
            default_name: thread.displayName,
            default_allday: allDay,
            default_start: serialize(start),
            default_stop: serialize(stop ?? start),
            default_partner_ids: [...new Set(partnerIds.filter(Boolean))],
            ...(isRecord && { default_res_model: thread.model, default_res_id: thread.id }),
        },
        // shows the meeting activity the event created on the record
        onRecordSaved: () => isRecord && thread.fetchThreadData(["activities"]),
    });
}

function wrapDatetimes(bodyEl, env, message, locales) {
    if (!bodyEl || !message.thread || !["comment", "email"].includes(message.message_type)) {
        return;
    }
    const now = luxon.DateTime.now();
    const timezone = authorZone(message);
    const today = now.setZone(timezone).startOf("day");
    const options = {
        anchor: (message.editedDate ?? message.date ?? now).setZone(timezone),
        locales,
        dateFormat: localization.dateFormat,
    };
    for (const textNodes of collectTextRuns(bodyEl)) {
        const text = textNodes.map((node) => node.data).join("");
        const slots = findDatetimes(text, options).filter(
            // a range is upcoming until its end
            ({ start, stop, allDay }) => (stop ?? start) >= (allDay ? today : now)
        );
        for (const slot of slots.reverse()) {
            wrapSlot(textNodes, slot, async () =>
                openEventDialog(env, message, await authorSlot(message, slot))
            );
        }
    }
}

/** Read each node's length before splitting it; slots are wrapped from last to first. */
function wrapSlot(textNodes, { index, length }, onClick) {
    let start = 0;
    for (const textNode of textNodes) {
        const from = Math.max(index - start, 0);
        const text = textNode.data.slice(from, Math.max(index + length - start, 0));
        start += textNode.length;
        const trimmed = text.trim();
        if (!trimmed) {
            continue;
        }
        const offset = from + text.indexOf(trimmed);
        const buttonEl = document.createElement("button");
        buttonEl.className = "o_calendar_message_datetime";
        // Inline styles also apply inside email bodies' shadow DOM.
        buttonEl.style.cssText =
            "padding: 0; border: 0; background: none; color: inherit; font: inherit;" +
            "text-decoration: underline; cursor: pointer;";
        buttonEl.title = _t("Schedule a meeting");
        textNode.splitText(offset + trimmed.length);
        buttonEl.append(textNode.splitText(offset));
        textNode.after(buttonEl);
        // Only generated buttons open the dialog, not matching classes in message HTML.
        buttonEl.addEventListener("click", (ev) => {
            ev.stopPropagation();
            onClick();
        });
    }
}

patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        // one call per page, before the first body is prepared
        onWillStart(async () => (this.calendarLocales = await loadLocales(this.env.services.orm)));
    },
    prepareMessageBody(bodyEl) {
        const roots = super.prepareMessageBody(...arguments);
        wrapDatetimes(bodyEl, this.env, this.message, this.calendarLocales ?? [user.lang, "en"]);
        return roots;
    },
});
