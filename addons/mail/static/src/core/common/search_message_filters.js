import { _t } from "@web/core/l10n/translation";
import { formatList } from "@web/core/l10n/utils/format_list";

const { DateTime, Interval } = luxon;

/**
 * The conversation search keeps the structure of the Odoo search view (facets with a label
 * and values, "Search … for:" quick rows, a toggle opening Filters next to recent searches)
 * and dresses it for chat: avatars, value icons, toggle chips. Each filter maps to one key of
 * the search plugin's `searchParams`; the server never receives a domain.
 */

/**
 * The filters, in facet order. `label` names the filter on its facet, `sectionLabel` its
 * section in the panel, `icon` its quick row.
 */
export const FILTERS = [
    { id: "author", label: _t("Author"), sectionLabel: _t("Author"), icon: "person" },
    {
        id: "mentions",
        label: _t("Mentions"),
        sectionLabel: _t("Mentions"),
        icon: "alternate_email",
    },
    { id: "contains", label: _t("Contains"), sectionLabel: _t("Contains"), icon: "attach_file" },
    { id: "date", label: _t("Date"), sectionLabel: _t("Date"), icon: "calendar_today" },
    { id: "thread", label: _t("Thread"), sectionLabel: _t("Threads"), icon: "forum" },
];

/** The searched text, shown as the last facet. */
export const TEXT_FILTER = { id: "text", label: _t("Text"), icon: "text_fields" };

/** Relative periods of the Date filter. `endDays`: days before today the period ends. */
export const DATE_PRESETS = [
    { id: "today", name: _t("Today"), days: 0 },
    { id: "yesterday", name: _t("Yesterday"), days: 1, endDays: 1 },
    { id: "7d", name: _t("Last 7 days"), days: 6 },
    { id: "30d", name: _t("Last 30 days"), days: 29 },
];

/**
 * What a message contains. Several are OR-ed. A document is any file that is not an image or
 * a voice message, so the three never overlap.
 */
export const HAS_OPTIONS = [
    { id: "document", name: _t("Document"), icon: "description" },
    { id: "image", name: _t("Image"), icon: "image" },
    { id: "voice", name: _t("Voice message"), icon: "mic" },
    { id: "link", name: _t("Link"), icon: "link" },
    { id: "odoo_link", name: _t("Record link"), icon: "deployed_code" },
    { id: "poll", name: _t("Poll"), icon: "bar_chart" },
];

/** @param {DateTime} day */
function dayFormat(day) {
    return day.hasSame(DateTime.local(), "year")
        ? { month: "short", day: "numeric" }
        : DateTime.DATE_MED;
}

/** @param {DateTime} day */
export function formatDay(day) {
    return day.toLocaleString(dayFormat(day));
}

/**
 * Name and avatar of a searched person: a member of the channel, or else anyone the store
 * knows (an author who left, or who the current user cannot list as a member).
 *
 * @param {import("models").DiscussChannel} channel
 * @param {"author_partner_ids"|"author_guest_ids"} key
 * @param {number} id
 * @returns {{ label: string, short?: string, avatarUrl?: string }}
 */
function personItem(channel, key, id) {
    const isPartner = key === "author_partner_ids";
    const member = channel?.channel_member_ids.find(
        (m) => (isPartner ? m.partner_id : m.guest_id)?.id === id
    );
    const persona =
        member?.persona ?? channel?.store[isPartner ? "res.partner" : "mail.guest"].get(id);
    if (!persona) {
        return { label: "…" };
    }
    const label = member?.isSelf ? _t("Me") : persona.displayName ?? persona.name;
    return { label, short: label.split(" ")[0], avatarUrl: persona.avatarUrl };
}

/**
 * "Last 7 days", "Nov 19 – 28", "After Nov 24", "Before Nov 28".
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
            : Interval.fromDateTimes(date.start, date.end).toLocaleString(dayFormat(date.start));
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
 * @property {{ label: string, short?: string, avatarUrl?: string, icon?: string }[]} items
 *   values, joined with "or" (`short`: first name, used when there are several)
 * @property {string[]} values the items' labels
 * @property {() => void} remove
 */

/**
 * Active conversation filters, in facet order, the searched text last. Also used for the
 * recent searches, the no-results state and Backspace (the last one).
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
            items,
            values: items.map((i) => i.label),
            remove,
        });
    };
    const authorKeys = ["author_partner_ids", "author_guest_ids"];
    const authors = authorKeys.flatMap((key) =>
        (params[key] ?? []).map((id) => personItem(channel, key, id))
    );
    if (authors.length) {
        push("author", authors, () => authorKeys.forEach((key) => set(key, undefined)));
    }
    const mentions = (params.mention_partner_ids ?? []).map((id) =>
        personItem(channel, "author_partner_ids", id)
    );
    if (mentions.length) {
        push("mentions", mentions, () => set("mention_partner_ids", undefined));
    }
    const has = HAS_OPTIONS.filter((h) => hasValues(params.has).includes(h.id));
    if (has.length) {
        push(
            "contains",
            has.map((h) => ({ label: h.name, icon: h.icon })),
            () => set("has", undefined)
        );
    }
    const date = dateLabel(params.date);
    if (date) {
        push("date", [{ label: date }], () => set("date", undefined));
    }
    if (params.main_only) {
        push("thread", [{ label: _t("This channel only") }], () => set("main_only", undefined));
    } else if (params.sub_channel_id) {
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
 * A facet read back as a sentence fragment that translates as a whole:
 * "Author: Marc Demo or Anita Oliver", "Text: “invoice”".
 *
 * @param {SearchFacet} facet
 */
export function facetTitle(facet) {
    return _t("%(filter)s: %(values)s", { filter: facet.label, values: facetValues(facet) });
}

/**
 * The values of a facet: "Marc Demo or Anita Oliver", "“invoice”".
 *
 * @param {SearchFacet} facet
 */
export function facetValues(facet) {
    return facet.id === "text"
        ? _t("“%(text)s”", { text: facet.values[0] })
        : formatList(facet.values, { style: "or" });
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
        params.has = hasValues(params.has).filter((id) => HAS_OPTIONS.some((h) => h.id === id));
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
