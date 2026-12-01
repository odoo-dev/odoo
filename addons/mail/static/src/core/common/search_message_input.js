import { MessageSearchPlugin } from "@mail/core/common/message_search_plugin";
import {
    Component,
    computed,
    signal,
    t,
    useListener,
    useOnChange,
    usePlugin,
    useProps,
} from "@odoo/owl";
import { SearchInput } from "@mail/core/common/search_input";
import {
    DATE_POINTS,
    DATE_PRESETS,
    getSearchMessageFacets,
    HAS_OPTIONS,
    historyEntryParams,
    OPERATOR_FRAGMENT,
    OPERATOR_KEYWORDS,
    presetDate,
    SEARCH_OPERATORS,
} from "@mail/core/common/search_message_filters";
import { useAncestors } from "@mail/core/common/ancestor_plugin";
import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useAutofocus, useService } from "@web/core/utils/hooks";

const { DateTime } = luxon;

/**
 * @typedef {Object} SearchFilter
 * @property {string|undefined} id value sent as `search_filter` to `_message_fetch` (`undefined` = All)
 * @property {TranslatedString} name
 */

/**
 * Supported message search filters for `_message_fetch`.
 * Keep in sync with `MESSAGE_SEARCH_FILTERS` in `mail/models/mail_message.py`.
 *
 * @type {SearchFilter[]}
 */
export const MESSAGE_SEARCH_FILTERS = [
    { id: undefined, name: _t("All") },
    { id: "messages", name: _t("Messages") },
    { id: "notes", name: _t("Notes") },
    { id: "activities", name: _t("Activities") },
    { id: "changes", name: _t("Changes") },
];

const DATE_SHORTCUT_TITLES = {
    after: _t("Date: after"),
    before: _t("Date: before"),
};

/**
 * PROPOSAL (channels): one field holding the filters as tokens and the free text. Focusing
 * it lists the filters (Author, Mentions, Contains, Date, Thread) and the recent searches;
 * picking or typing a filter keyword lists its values. The chatter keeps the original input.
 */
export class SearchMessageInput extends Component {
    static template = "mail.SearchMessageInput";
    static components = { DateTimePicker, Dropdown, DropdownItem, SearchInput };

    setup() {
        super.setup();
        this.ancestors = useAncestors();
        this.store = useService("mail.store");
        this.MESSAGE_SEARCH_FILTERS = MESSAGE_SEARCH_FILTERS;
        this.messageSearch = usePlugin(MessageSearchPlugin);
        this.props = useProps({
            closeSearch: t.function([]).optional(),
            thread: t.instanceOf(this.store["mail.thread"]),
        });
        this.inputRef = signal.ref();
        /** Text of the field: free text, possibly ending with an operator being typed. */
        this.draft = signal(this.messageSearch.searchTerm());
        this.focused = signal(false);
        /** Closed after a pick or Escape, until the user types or clicks the field again. */
        this.dismissed = signal(false);
        this.activeItem = signal(0);
        /** "after" | "before" | "range" while the calendar is shown in the dropdown. */
        this.pickingDate = signal(null);
        this.draftRange = signal([null, null]);
        this.fragment = computed(() => {
            const match = this.draft().match(OPERATOR_FRAGMENT);
            return (
                match && {
                    op: OPERATOR_KEYWORDS[match[2].toLowerCase()],
                    query: match[3],
                    index: match.index + match[1].length,
                }
            );
        });
        this.mode = computed(() => {
            if (!this.channel || !this.focused() || this.dismissed()) {
                return null;
            }
            if (this.pickingDate()) {
                return "calendar";
            }
            if (this.fragment()) {
                return "values";
            }
            return this.draft().trim() ? null : "options";
        });
        if (this.channel) {
            this.messageSearch.loadHistory();
            useAutofocus({ ref: this.inputRef });
            this.channel.loadMoreSubChannels?.();
        }
        // The searched text is the field without the operator being typed.
        useOnChange(
            () => [this.draft()],
            (draft) => {
                const fragment = this.fragment();
                const term = (fragment ? draft.slice(0, fragment.index) : draft).trim();
                if (term !== this.messageSearch.searchTerm().trim()) {
                    this.messageSearch.searchTerm.set(term);
                }
                this.activeItem.set(0);
            },
            { initialRun: false }
        );
        useListener(
            window,
            "keydown",
            (ev) => {
                if (ev.key !== "Escape") {
                    return;
                }
                if (this.mode()) {
                    this.closeMenu();
                    return;
                }
                this.props.closeSearch?.();
            },
            { capture: true }
        );
    }

    get channel() {
        return this.props.thread.channel;
    }

    get facets() {
        return this.channel ? getSearchMessageFacets(this.messageSearch, this.channel) : [];
    }

    get inputPlaceholder() {
        return _t("Search %(threadName)s", { threadName: this.props.thread.displayName });
    }

    get params() {
        return this.messageSearch.searchParams();
    }

    // Dropdown content ------------------------------------------------------

    /** Rows of the dropdown, in keyboard order. */
    get items() {
        if (this.mode() === "options") {
            return [
                ...SEARCH_OPERATORS.map((op) => ({
                    key: `op-${op.id}`,
                    kind: "operator",
                    op,
                    pick: () => this.insertOperator(`${op.keyword}:`),
                })),
                ...this.messageSearch.history().map((entry, index) => ({
                    key: `history-${index}`,
                    kind: "history",
                    entry,
                    tokens: getSearchMessageFacets(
                        {
                            searchParams: () => historyEntryParams(entry.params),
                            setSearchParam() {},
                        },
                        this.channel
                    ),
                    when: DateTime.fromMillis(entry.at ?? Date.now()).toRelative(),
                    pick: () => this.applyHistory(entry),
                })),
            ];
        }
        if (this.mode() === "values") {
            return this.valueItems(this.fragment().op, this.fragment().query.toLowerCase());
        }
        return [];
    }

    get operatorItems() {
        return this.items.filter((item) => item.kind === "operator");
    }

    get historyItems() {
        return this.items.filter((item) => item.kind === "history");
    }

    /** @param {Object} item */
    isActiveItem(item) {
        return this.items[this.activeItem()]?.key === item.key;
    }

    get valuesTitle() {
        const op = this.fragment()?.op;
        return SEARCH_OPERATORS.find((o) => o.id === op)?.name ?? DATE_SHORTCUT_TITLES[op];
    }

    get members() {
        return [...(this.channel?.channel_member_ids ?? [])]
            .filter((m) => m.persona)
            .sort((m1, m2) => (m1.isSelf ? -1 : m2.isSelf ? 1 : m1.name.localeCompare(m2.name)));
    }

    get subChannels() {
        return this.channel?.sub_channel_ids ?? [];
    }

    /**
     * @param {string} op
     * @param {string} query lowercased
     */
    valueItems(op, query) {
        const match = (text) => !query || text.toLowerCase().includes(query);
        const today = DateTime.local().startOf("day");
        switch (op) {
            case "author":
            case "mentions":
                return this.members
                    .filter(
                        (m) =>
                            (op === "author" || m.partner_id) &&
                            (match(m.name) || (m.isSelf && match(_t("me"))))
                    )
                    .slice(0, 8)
                    .map((member) => ({
                        key: `member-${member.id}`,
                        kind: "member",
                        member,
                        pick: () =>
                            op === "author" ? this.addAuthor(member) : this.addMention(member),
                    }));
            case "contains":
                return HAS_OPTIONS.filter((h) => match(h.name)).map((has) => ({
                    key: `has-${has.id}`,
                    kind: "value",
                    icon: has.icon,
                    label: has.name,
                    pick: () => this.pickValue("has", has.id),
                }));
            case "thread":
                return this.subChannels
                    .filter((c) => match(c.displayName))
                    .slice(0, 8)
                    .map((sub) => ({
                        key: `in-${sub.id}`,
                        kind: "value",
                        icon: "forum",
                        label: sub.displayName,
                        pick: () => this.pickValue("sub_channel_id", sub.id),
                    }));
            case "date":
                return [
                    ...DATE_PRESETS.filter((p) => match(p.name)).map((preset) => ({
                        key: `date-${preset.id}`,
                        kind: "value",
                        icon: "calendar_today",
                        label: preset.name,
                        pick: () => this.pickValue("date", presetDate(preset)),
                    })),
                    this.calendarItem("after", _t("After…")),
                    this.calendarItem("before", _t("Before…")),
                    this.calendarItem("range", _t("Between…")),
                ].filter((item) => match(item.label));
            case "after":
            case "before":
                return [
                    ...DATE_POINTS.filter((p) => match(p.name)).map((point) => ({
                        key: `${op}-${point.id}`,
                        kind: "value",
                        icon: "calendar_today",
                        label: point.name,
                        pick: () => this.pickDay(op, today.minus({ days: point.days })),
                    })),
                    this.calendarItem(op, _t("Pick a date…")),
                ];
        }
        return [];
    }

    /**
     * @param {"after"|"before"|"range"} op
     * @param {string} label
     */
    calendarItem(op, label) {
        return {
            key: `${op}-calendar`,
            kind: "value",
            icon: "calendar_today",
            label,
            pick: () => {
                this.draftRange.set([null, null]);
                this.pickingDate.set(op);
            },
        };
    }

    // Actions ---------------------------------------------------------------

    focusInput() {
        this.inputRef()?.focus();
    }

    closeMenu() {
        this.dismissed.set(true);
        this.pickingDate.set(null);
    }

    /** Drop the operator being typed from the field. */
    removeFragment() {
        const fragment = this.fragment();
        if (fragment) {
            this.draft.set(this.draft().slice(0, fragment.index));
        }
    }

    /** @param {string} insert */
    insertOperator(insert) {
        const draft = this.draft();
        this.draft.set(`${draft}${draft && !draft.endsWith(" ") ? " " : ""}${insert}`);
        this.dismissed.set(false);
        this.focusInput();
    }

    /**
     * @param {string} key
     * @param {any} value
     */
    pickValue(key, value) {
        this.messageSearch.setSearchParam(key, value);
        this.removeFragment();
        this.closeMenu();
        this.focusInput();
    }

    /** @param {import("models").ChannelMember} member */
    addAuthor(member) {
        const key = member.partner_id ? "author_partner_ids" : "author_guest_ids";
        const ids = new Set(this.params[key] ?? []);
        ids.add(member.persona.id);
        this.pickValue(key, [...ids]);
    }

    /** @param {import("models").ChannelMember} member */
    addMention(member) {
        const ids = new Set(this.params.mention_partner_ids ?? []);
        ids.add(member.partner_id.id);
        this.pickValue("mention_partner_ids", [...ids]);
    }

    /**
     * @param {"after"|"before"} op
     * @param {DateTime} day
     */
    pickDay(op, day) {
        const date = this.params.date;
        const kept = date && !date.preset && !date.range ? date : {};
        this.pickValue("date", { ...kept, [op === "after" ? "start" : "end"]: day });
    }

    /** @param {DateTime|[DateTime, DateTime]} value */
    onSelectDate(value) {
        const op = this.pickingDate();
        if (op !== "range") {
            this.pickingDate.set(null);
            this.pickDay(op, value);
            return;
        }
        const [start, end] = value;
        const first = this.draftRange()[0];
        if (!first) {
            this.draftRange.set([start ?? end, null]);
            return;
        }
        let [from, to] = [first, end ?? start];
        if (to < from) {
            [from, to] = [to, from];
        }
        this.pickingDate.set(null);
        this.pickValue("date", { start: from, end: to, range: true });
    }

    /** @param {Object} entry */
    applyHistory(entry) {
        this.messageSearch.searchParams.set(historyEntryParams(entry.params));
        this.draft.set(entry.term);
        this.closeMenu();
        this.focusInput();
    }

    /** @param {number} index */
    removeHistory(index) {
        this.messageSearch.saveHistory(this.messageSearch.history().filter((_, i) => i !== index));
    }

    clearAll() {
        this.draft.set("");
        this.messageSearch.reset();
        this.dismissed.set(false);
        this.focusInput();
    }

    // Field events ----------------------------------------------------------

    onFocus() {
        this.focused.set(true);
    }

    onBlur() {
        this.focused.set(false);
        this.pickingDate.set(null);
    }

    onClickField() {
        this.dismissed.set(false);
        this.focusInput();
    }

    onInput() {
        this.dismissed.set(false);
    }

    /** @param {KeyboardEvent} ev */
    onKeydown(ev) {
        const items = this.items;
        if (this.mode() && items.length) {
            if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
                ev.preventDefault();
                const delta = ev.key === "ArrowDown" ? 1 : -1;
                this.activeItem.set((this.activeItem() + delta + items.length) % items.length);
                return;
            }
            if (ev.key === "Enter" || (ev.key === "Tab" && this.fragment())) {
                ev.preventDefault();
                items[this.activeItem()]?.pick();
                return;
            }
        }
        if (ev.key === "Backspace" && !this.draft()) {
            // Backspace in an empty field removes the last token.
            this.facets.at(-1)?.remove();
            return;
        }
        this.onKeydownChatter(ev);
    }

    /** @param {SearchFilter} searchFilter */
    onChangeSearchFilter(searchFilter) {
        if (searchFilter.id !== this.messageSearch.searchFilter()) {
            this.messageSearch.searchFilter.set(searchFilter.id);
        }
    }

    /**
     * Enter / Shift+Enter (or ↓ / ↑) step through the results, like "Find" in a browser.
     *
     * @param {KeyboardEvent} ev
     */
    onKeydownChatter(ev) {
        if (ev.key === "Enter" || ev.key === "ArrowDown") {
            ev.preventDefault();
            this.messageSearch.step(ev.key === "Enter" && ev.shiftKey ? -1 : 1);
        } else if (ev.key === "ArrowUp") {
            ev.preventDefault();
            this.messageSearch.step(-1);
        }
    }
}
