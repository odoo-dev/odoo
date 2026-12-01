import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

/**
 * PROPOSAL: the conversation search keeps the structure of the Odoo search view (facets with
 * a label and values, "Search … for:" quick rows, a toggle opening Filters next to recent
 * searches) and dresses it for chat: icon labels, avatars, visual filter controls. Each
 * filter maps to one key of the search plugin's `searchParams`; the server never receives a
 * domain. Labels are plain nouns so that they translate on their own.
 */

/** The filters, in facet order. `icon` is the facet label; `label` its tooltip and title. */
export const FILTERS = [
    { id: "author", label: _t("Author"), icon: "person" },
    { id: "mentions", label: _t("Mentions"), icon: "alternate_email" },
    { id: "contains", label: _t("Contains"), icon: "attach_file" },
    { id: "date", label: _t("Date"), icon: "calendar_today" },
    { id: "thread", label: _t("Thread"), icon: "forum" },
];

/** The searched text, shown as the last facet. */
export const TEXT_FILTER = { id: "text", label: _t("Text"), icon: "text_fields" };

/** Relative periods of the Date filter. `endDays`: days before today the period ends. */
export const DATE_PRESETS = [
    { id: "today", name: _t("Today"), short: _t("Today"), days: 0 },
    { id: "yesterday", name: _t("Yesterday"), short: _t("Yesterday"), days: 1, endDays: 1 },
    { id: "7d", name: _t("Last 7 days"), short: _t("7 days"), days: 6 },
    { id: "30d", name: _t("Last 30 days"), short: _t("30 days"), days: 29 },
];

export const HAS_OPTIONS = [
    { id: "file", name: _t("File"), icon: "attach_file" },
    { id: "image", name: _t("Image"), icon: "image" },
    { id: "link", name: _t("Link"), icon: "link" },
    {
        id: "odoo_link",
        name: _t("Record"),
        icon: "deployed_code",
        title: _t("Link to an Odoo record"),
    },
    { id: "poll", name: _t("Poll"), icon: "bar_chart" },
    { id: "voice", name: _t("Voice"), icon: "mic", title: _t("Voice message") },
];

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
 * @returns {{ label: string, avatarUrl?: string }}
 */
function memberItem(channel, key, id) {
    const member = channel?.channel_member_ids.find(
        (m) => (key === "author_partner_ids" ? m.partner_id : m.guest_id)?.id === id
    );
    if (!member) {
        return { label: "…" };
    }
    const label = member.isSelf ? _t("Me") : member.name;
    return { label, short: label.split(" ")[0], avatarUrl: member.persona.avatarUrl };
}

/**
 * "Last 7 days", "Nov 19 – Nov 28", "After Nov 24", "Before Nov 28".
 *
 * @param {{ preset?: string, start?: DateTime, end?: DateTime }} [date]
 */
export function dateLabel(date) {
    if (!date) {
        return "";
    }
    if (date.preset) {
        return DATE_PRESETS.find((p) => p.id === date.preset)?.name ?? date.preset;
    }
    if (date.start && date.end) {
        return date.start.hasSame(date.end, "day")
            ? formatDay(date.start)
            : formatDay(date.start) + " – " + formatDay(date.end);
    }
    if (date.start) {
        return _t("After %(day)s", { day: formatDay(date.start) });
    }
    return date.end ? _t("Before %(day)s", { day: formatDay(date.end) }) : "";
}

/**
 * @typedef {Object} SearchFacet
 * @property {string} id one of FILTERS, or "text"
 * @property {string} label filter name, e.g. "Author"
 * @property {string} icon facet label icon
 * @property {{ label: string, short?: string, avatarUrl?: string }[]} items values, joined
 *   with "or" (`short`: first name, used when there are several)
 * @property {string[]} values the items' labels
 * @property {() => void} remove
 */

/**
 * Active conversation filters, in facet order, the searched text last. Also used for the
 * recent searches, the no-results summary and Backspace (the last one).
 *
 * @param {{ searchParams: () => Object, searchTerm?: () => string, setSearchParam: Function }} messageSearch
 * @param {import("models").DiscussChannel} channel
 * @returns {SearchFacet[]}
 */
export function getSearchMessageFacets(messageSearch, channel) {
    const params = messageSearch.searchParams();
    const set = (key, value) => messageSearch.setSearchParam(key, value);
    const facets = [];
    const push = (id, items, remove) => {
        const filter = id === "text" ? TEXT_FILTER : FILTERS.find((f) => f.id === id);
        facets.push({
            id,
            label: filter.label,
            icon: filter.icon,
            items,
            values: items.map((i) => i.label),
            remove,
        });
    };
    const authorKeys = ["author_partner_ids", "author_guest_ids"];
    const authors = authorKeys.flatMap((key) =>
        (params[key] ?? []).map((id) => memberItem(channel, key, id))
    );
    if (authors.length) {
        push("author", authors, () => authorKeys.forEach((key) => set(key, undefined)));
    }
    const mentions = (params.mention_partner_ids ?? []).map((id) =>
        memberItem(channel, "author_partner_ids", id)
    );
    if (mentions.length) {
        push("mentions", mentions, () => set("mention_partner_ids", undefined));
    }
    const has = HAS_OPTIONS.filter((h) => hasValues(params.has).includes(h.id));
    if (has.length) {
        push(
            "contains",
            has.map((h) => ({ label: h.title ?? h.name })),
            () => set("has", undefined)
        );
    }
    const date = dateLabel(params.date);
    if (date) {
        push("date", [{ label: date }], () => set("date", undefined));
    }
    if (params.sub_channel_id) {
        const sub = channel?.sub_channel_ids.find((c) => c.id === params.sub_channel_id);
        push("thread", [{ label: sub?.displayName ?? "…" }], () =>
            set("sub_channel_id", undefined)
        );
    }
    const term = messageSearch.searchTerm?.().trim();
    if (term) {
        push("text", [{ label: term }], () => messageSearch.searchTerm.set(""));
    }
    return facets;
}

/**
 * A search read back with the filter names, which translate on their own:
 * "Author: Anita Oliver · Contains: File · Text: “invoice”".
 *
 * @param {SearchFacet[]} facets
 */
export function summaryText(facets) {
    const or = " " + _t("or") + " ";
    return facets
        .map((facet) =>
            facet.id === "text"
                ? facet.label + ": “" + facet.values[0] + "”"
                : facet.label + ": " + facet.values.join(or)
        )
        .join(" · ");
}

/** `has` used to be a single value; it is now a list (OR-ed). */
export function hasValues(has) {
    return !has ? [] : typeof has === "string" ? [has] : has;
}

/**
 * Search params of a recent search, with dates back to luxon (presets recomputed from today).
 *
 * @param {Object} stored
 */
export function historyEntryParams(stored) {
    const { date, ...params } = stored;
    if (params.has) {
        params.has = hasValues(params.has);
    }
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
