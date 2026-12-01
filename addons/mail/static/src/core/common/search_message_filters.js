import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

/**
 * PROPOSAL: the conversation search filters, shown as Odoo-style facets in the search field
 * ("Author: Marc Demo", "Date: Last 7 days"). Each filter maps to one key of the search
 * plugin's `searchParams`; the server never receives a domain. Filters can also be typed
 * with a keyword (`author:`, or the chat-app style alias `from:`).
 */

/** Relative periods of the Date filter. `endDays`: days before today the period ends. */
export const DATE_PRESETS = [
    { id: "today", name: _t("Today"), days: 0 },
    { id: "yesterday", name: _t("Yesterday"), days: 1, endDays: 1 },
    { id: "7d", name: _t("Last 7 days"), days: 6 },
    { id: "30d", name: _t("Last 30 days"), days: 29 },
];

/** Relative days offered after typing `after:` / `before:`. */
export const DATE_POINTS = [
    { id: "today", name: _t("Today"), days: 0 },
    { id: "yesterday", name: _t("Yesterday"), days: 1 },
    { id: "7d", name: _t("A week ago"), days: 7 },
    { id: "30d", name: _t("A month ago"), days: 30 },
];

export const HAS_OPTIONS = [
    { id: "file", name: _t("File"), icon: "attach_file" },
    { id: "image", name: _t("Image"), icon: "image" },
    { id: "link", name: _t("Link"), icon: "link" },
    { id: "odoo_link", name: _t("Record link"), icon: "deployed_code" },
    { id: "poll", name: _t("Poll"), icon: "bar_chart" },
    { id: "voice", name: _t("Voice message"), icon: "mic" },
];

/**
 * The filters listed when the field is focused, in order. `keyword` is put in the field
 * when the row is picked; `aliases` are other keywords that can be typed for it.
 */
export const SEARCH_OPERATORS = [
    {
        id: "author",
        keyword: "author",
        aliases: ["from"],
        icon: "person",
        name: _t("Author"),
        hint: _t("Who posted the message"),
    },
    {
        id: "mentions",
        keyword: "mentions",
        aliases: [],
        icon: "alternate_email",
        name: _t("Mentions"),
        hint: _t("Who is mentioned in it"),
    },
    {
        id: "contains",
        keyword: "contains",
        aliases: ["has"],
        icon: "attach_file",
        name: _t("Contains"),
        hint: _t("File, image, link, poll…"),
    },
    {
        id: "date",
        keyword: "date",
        aliases: ["during"],
        icon: "calendar_today",
        name: _t("Date"),
        hint: _t("Today, last 7 days, after, before…"),
    },
    {
        id: "thread",
        keyword: "thread",
        aliases: ["in"],
        icon: "forum",
        name: _t("Thread"),
        hint: _t("Only one thread of the channel"),
    },
];

/** Typed keyword → filter id. `after:` / `before:` stay shortcuts into the Date filter. */
export const OPERATOR_KEYWORDS = Object.fromEntries([
    ...SEARCH_OPERATORS.flatMap((op) => [op.keyword, ...op.aliases].map((kw) => [kw, op.id])),
    ["after", "after"],
    ["before", "before"],
]);

/** `author:an` being typed at the end of the field: keyword and what follows it. */
export const OPERATOR_FRAGMENT = new RegExp(
    `(^|\\s)(${Object.keys(OPERATOR_KEYWORDS).join("|")}):(\\S*)$`,
    "i"
);

/** @param {DateTime} day */
export function formatDay(day) {
    return day.toLocaleString(
        day.hasSame(DateTime.local(), "year")
            ? { month: "short", day: "numeric" }
            : DateTime.DATE_MED
    );
}

/**
 * @param {import("models").DiscussChannel} channel
 * @param {"author_partner_ids"|"author_guest_ids"} key
 * @param {number} id
 */
function memberLabel(channel, key, id) {
    const member = channel?.channel_member_ids.find(
        (m) => (key === "author_partner_ids" ? m.partner_id : m.guest_id)?.id === id
    );
    if (!member) {
        return "…";
    }
    return member.isSelf ? _t("Me") : member.name;
}

/**
 * "Last 7 days", "Nov 19 – Nov 28", "After Nov 24", "Before Nov 28".
 *
 * @param {{ preset?: string, start?: DateTime, end?: DateTime }} [date]
 */
function dateFacetLabel(date) {
    if (!date) {
        return "";
    }
    if (date.preset) {
        return DATE_PRESETS.find((p) => p.id === date.preset)?.name ?? date.preset;
    }
    if (date.start && date.end) {
        return date.start.hasSame(date.end, "day")
            ? formatDay(date.start)
            : `${formatDay(date.start)} – ${formatDay(date.end)}`;
    }
    if (date.start) {
        return _t("After %(day)s", { day: formatDay(date.start) });
    }
    return date.end ? _t("Before %(day)s", { day: formatDay(date.end) }) : "";
}

/**
 * @typedef {Object} SearchFacet
 * @property {string} id
 * @property {string} op filter label shown in the token, e.g. "Author"
 * @property {string[]} values joined with "or"
 * @property {() => void} remove
 */

/**
 * Active conversation filters, in the order they are shown as tokens. Also used for the
 * history rows, the no-results summary and Backspace (removes the last one).
 *
 * @param {{ searchParams: () => Object, setSearchParam: Function }} messageSearch
 * @param {import("models").DiscussChannel} channel
 * @returns {SearchFacet[]}
 */
export function getSearchMessageFacets(messageSearch, channel) {
    const params = messageSearch.searchParams();
    const set = (key, value) => messageSearch.setSearchParam(key, value);
    const facets = [];
    const authorKeys = ["author_partner_ids", "author_guest_ids"];
    const authors = authorKeys.flatMap((key) =>
        (params[key] ?? []).map((id) => memberLabel(channel, key, id))
    );
    if (authors.length) {
        facets.push({
            id: "author",
            op: _t("Author"),
            values: authors,
            remove: () => authorKeys.forEach((key) => set(key, undefined)),
        });
    }
    const mentions = (params.mention_partner_ids ?? []).map((id) =>
        memberLabel(channel, "author_partner_ids", id)
    );
    if (mentions.length) {
        facets.push({
            id: "mentions",
            op: _t("Mentions"),
            values: mentions,
            remove: () => set("mention_partner_ids", undefined),
        });
    }
    const has = HAS_OPTIONS.find((h) => h.id === params.has);
    if (has) {
        facets.push({
            id: "contains",
            op: _t("Contains"),
            values: [has.name],
            remove: () => set("has", undefined),
        });
    }
    const dateLabel = dateFacetLabel(params.date);
    if (dateLabel) {
        facets.push({
            id: "date",
            op: _t("Date"),
            values: [dateLabel],
            remove: () => set("date", undefined),
        });
    }
    if (params.sub_channel_id) {
        const sub = channel?.sub_channel_ids.find((c) => c.id === params.sub_channel_id);
        facets.push({
            id: "thread",
            op: _t("Thread"),
            values: [sub?.displayName ?? "…"],
            remove: () => set("sub_channel_id", undefined),
        });
    }
    return facets;
}

/**
 * Search params of a recent search, with dates back to luxon (presets recomputed from today).
 *
 * @param {Object} stored
 */
export function historyEntryParams(stored) {
    const { date, ...params } = stored;
    if (date) {
        const preset = DATE_PRESETS.find((p) => p.id === date.preset);
        params.date = preset
            ? presetDate(preset)
            : {
                  ...(date.start && { start: DateTime.fromISO(date.start) }),
                  ...(date.end && { end: DateTime.fromISO(date.end) }),
                  range: Boolean(date.range),
              };
    }
    return params;
}

/** @param {{ id: string, days: number, endDays?: number }} preset */
export function presetDate(preset) {
    const today = DateTime.local().startOf("day");
    return {
        preset: preset.id,
        start: today.minus({ days: preset.days }),
        end: today.minus({ days: preset.endDays ?? 0 }),
    };
}
