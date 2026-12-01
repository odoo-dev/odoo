import { MessageSearchPlugin } from "@mail/core/common/message_search_plugin";
import {
    Component,
    computed,
    markup,
    signal,
    t,
    useListener,
    usePlugin,
    useProps,
} from "@odoo/owl";
import { SearchInput } from "@mail/core/common/search_input";
import {
    dateLabel,
    DATE_PRESETS,
    facetTitle,
    facetValues,
    FILTERS,
    getSearchMessageFacets,
    HAS_OPTIONS,
    hasValues,
    historyEntryParams,
    presetDate,
} from "@mail/core/common/search_message_filters";
import { useAncestors } from "@mail/core/common/ancestor_plugin";
import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { CheckboxItem } from "@web/core/dropdown/checkbox_item";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { _t } from "@web/core/l10n/translation";
import { formatList } from "@web/core/l10n/utils/format_list";
import { uniqueId } from "@web/core/utils/functions";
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

/** Latest posters listed first in the member dropdowns, after "Me". */
const RECENT_POSTERS = 5;
/** Selected people shown by name on a member dropdown, before "+N". */
const SUMMARY_NAMES = 2;
/** Wait after the last key before asking the server for members. */
const MEMBER_SEARCH_DELAY = 250;
/** Members listed under an expanded "Search author for: …" row. */
const MAX_MATCHES = 8;
/** Avatars previewed on a "Search author for: …" row. */
const PREVIEW_AVATARS = 3;

/** Selector of the member dropdowns' menus, rendered outside the component. */
const SELECT_MENU = ".o-mail-SearchSelect-menu";

/**
 * Conversation search of channels: the Odoo search view, dressed for chat.
 * - Facets keep Odoo's structure (label, values joined by "or", ✕), with avatars for people
 *   and icons for content types. The text is searched as typed; once the field is left it
 *   becomes the last facet, and clicking it edits it again.
 * - Typing shows Odoo's quick rows, "Search author for: mar", with a preview of who matches.
 * - The toggle opens the panel: Filters (member dropdowns, toggle chips) next to Recent, with
 *   a live result count.
 * The chatter keeps the original input.
 */
export class SearchMessageInput extends Component {
    static template = "mail.SearchMessageInput";
    static components = {
        CheckboxItem,
        DateTimePicker,
        Dropdown,
        DropdownItem,
        SearchInput,
    };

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
        this.rootRef = signal.ref();
        this.inputRef = signal.ref();
        /** Prefix of the ids tying the field to its menu and active row, for screen readers. */
        this.uid = uniqueId("o-mail-SearchMessageInput-");
        /** Text in the input, searched as typed. Empty once it shows as the Text facet. */
        this.draft = signal("");
        /** The Text facet is back in the input; `textBefore` restores it on Escape. */
        this.editingText = signal(false);
        this.textBefore = "";
        this.focused = signal(false);
        /** Menus stay closed after a pick or Escape, until the user types or clicks again. */
        this.dismissed = signal(false);
        this.panelOpen = signal(false);
        /** Quick rows expanded (▸) to list their matches. */
        this.expanded = signal(new Set());
        /** Member dropdown ("author" | "mentions") open in the panel, and its filter text. */
        this.selectOpen = signal(null);
        this.selectFilter = signal("");
        this.selectStates = {
            author: useDropdownState(),
            mentions: useDropdownState(),
        };
        this.memberSearchTimeout = null;
        /** Panel section briefly highlighted after clicking its facet. */
        this.flashSection = signal(null);
        /** Highlighted row; -1 = none, so Enter still steps through the results. */
        this.activeItem = signal(-1);
        /** "range" | "after" | "before" while the calendar replaces the panel. */
        this.pickingDate = signal(null);
        this.draftRange = signal([null, null]);
        this.mode = computed(() => {
            if (!this.channel || !this.focused()) {
                return null;
            }
            if (this.pickingDate()) {
                return "calendar";
            }
            if (this.dismissed()) {
                return null;
            }
            if (this.panelOpen()) {
                return "panel";
            }
            if (this.draft().trim()) {
                return "quick";
            }
            const idle = !this.facets.length && this.messageSearch.history().length;
            return idle ? "recent" : null;
        });
        if (this.channel) {
            this.messageSearch.loadHistory();
            useAutofocus({ ref: this.inputRef });
            this.channel.loadMoreSubChannels?.();
        }
        useListener(
            window,
            "keydown",
            (ev) => {
                // Only an Escape from the search itself (field, panel, results) is ours: the
                // composer, pickers and dialogs keep theirs. The member dropdowns, rendered
                // elsewhere, close themselves.
                if (
                    ev.key !== "Escape" ||
                    !ev.target.closest?.(".o-mail-SearchMessageInput, .o-mail-SearchMessageResult")
                ) {
                    return;
                }
                if (this.mode() || this.editingText()) {
                    // close the menu first, then cancel the edit: the field keeps the focus
                    ev.stopPropagation();
                    ev.preventDefault();
                    if (this.mode()) {
                        this.closeMenu();
                    } else {
                        this.cancelEdit();
                    }
                    this.focusInput();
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

    get params() {
        return this.messageSearch.searchParams();
    }

    /** All facets, the text last (shown as a facet only once it left the input). */
    get facets() {
        if (!this.channel) {
            return [];
        }
        const facets = getSearchMessageFacets(this.messageSearch, this.channel);
        return this.draft() || this.editingText() ? facets.filter((f) => f.id !== "text") : facets;
    }

    get filterCount() {
        return this.facets.filter((f) => f.id !== "text").length;
    }

    get hasAnything() {
        return Boolean(this.draft() || this.facets.length);
    }

    get inputPlaceholder() {
        return this.facets.length
            ? _t("Search…")
            : _t("Search %(threadName)s", { threadName: this.props.thread.displayName });
    }

    get ariaLabel() {
        return _t("Search %(threadName)s", { threadName: this.props.thread.displayName });
    }

    /** Menus listing rows (quick, recent) are listboxes the field points into. */
    get isListbox() {
        return this.mode() === "quick" || this.mode() === "recent";
    }

    get menuId() {
        return `${this.uid}-menu`;
    }

    /** @param {Object} item */
    rowId(item) {
        return `${this.uid}-${item.key}`;
    }

    /** Id of the highlighted row, announced while the focus stays in the field. */
    get activeDescendant() {
        const item = this.isListbox && this.items[this.activeItem()];
        return item ? this.rowId(item) : undefined;
    }

    /** @param {Object} facet */
    facetTitle(facet) {
        return facetTitle(facet);
    }

    /** @param {Object} facet */
    facetValues(facet) {
        return facetValues(facet);
    }

    /** @param {Object} facet */
    facetHint(facet) {
        return facet.id === "text" ? _t("Edit the text") : _t("Show this filter");
    }

    /** @param {Object} facet */
    removeFacetLabel(facet) {
        return _t("Remove the filter %(filter)s", { filter: facetTitle(facet) });
    }

    /** @param {number} count */
    moreValuesText(count) {
        return _t("+%(count)s", { count });
    }

    /**
     * The sentence of a quick row, one translation per field, the typed text emphasized.
     *
     * @param {Object} item
     */
    quickRowText(item) {
        const query = markup`<em class="o-mail-SearchQuick-query">${item.query}</em>`;
        switch (item.field) {
            case "author":
                return _t("Search author for: %(query)s", { query });
            case "mentions":
                return _t("Search mentions for: %(query)s", { query });
            case "thread":
                return _t("Search threads for: %(query)s", { query });
        }
        return _t("Search messages for: %(query)s", { query });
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
     * Order of the member dropdowns: me and the latest posters of this conversation on top,
     * then everyone by name.
     */
    get memberOrder() {
        const members = this.members;
        const byPersona = new Map(members.map((m) => [m.persona, m]));
        const recent = [];
        for (const message of [...this.props.thread.messages].reverse()) {
            const member = byPersona.get(message.author);
            if (member && !member.isSelf && !recent.includes(member)) {
                recent.push(member);
            }
            if (recent.length >= RECENT_POSTERS) {
                break;
            }
        }
        const top = [...members.filter((m) => m.isSelf), ...recent];
        return { top, rest: members.filter((m) => !top.includes(m)) };
    }

    /**
     * Text of a member dropdown: "Anyone", "Marc Demo or Anita Oliver", "Marc Demo +2".
     *
     * @param {import("models").ChannelMember[]} selected
     */
    selectSummary(selected) {
        const name = (m) => (m.isSelf ? _t("Me") : m.name);
        if (!selected.length) {
            return _t("Anyone");
        }
        if (selected.length <= SUMMARY_NAMES) {
            return formatList(selected.map(name), { style: "or" });
        }
        return _t("%(name)s +%(count)s", { name: name(selected[0]), count: selected.length - 1 });
    }

    /** Members of the channel not loaded yet (big channels load them in pages). */
    get hasUnloadedMembers() {
        return (this.channel?.member_count ?? 0) > this.members.length;
    }

    /** Live status at the bottom of the panel, so filters can be tuned before closing it. */
    get footerText() {
        const search = this.messageSearch;
        if (!search.isActive()) {
            return _t("Pick filters or type to search");
        }
        if (search.loading() && !search.searched()) {
            return _t("Searching…");
        }
        const count = search.messages().length;
        if (!count) {
            return _t("No messages match");
        }
        if (count === 1 && !search.hasMore()) {
            return _t("1 message");
        }
        return _t("%(count)s messages", { count: search.hasMore() ? `${count}+` : count });
    }

    // Menu content ----------------------------------------------------------

    /** Rows of the open menu, in keyboard order. */
    get items() {
        switch (this.mode()) {
            case "quick":
                return this.quickItems(this.draft().trim());
            case "recent":
                return this.recentItems;
            case "panel":
                return [...this.panelItems, ...this.recentItems];
        }
        return [];
    }

    /** @param {string} section */
    sectionItems(section) {
        return this.items.filter((item) => item.section === section);
    }

    /** @param {Object} item */
    isActiveItem(item) {
        return this.items[this.activeItem()]?.key === item.key;
    }

    get recentItems() {
        if (this.filterCount || this.draft()) {
            return []; // a starting point: only while nothing is set
        }
        return this.messageSearch.history().map((entry, index) => {
            const facets = getSearchMessageFacets(
                {
                    searchParams: () => historyEntryParams(entry.params),
                    searchTerm: () => entry.term,
                    setSearchParam() {},
                },
                this.channel
            );
            return {
                key: `recent-${index}`,
                section: "recent",
                index,
                facets,
                label: facets.map(facetTitle).join(", "),
                hint: DateTime.fromMillis(entry.at ?? Date.now()).toRelative({ style: "short" }),
                pick: () => this.applyHistory(entry),
                remove: () => this.removeHistory(index),
            };
        });
    }

    /**
     * Odoo quick rows: "Search messages for: x" first, then one row per filter with matches,
     * previewing them; ▸ lists them to pick one.
     *
     * @param {string} query
     */
    quickItems(query) {
        const q = query.toLowerCase();
        const matches = (m) =>
            m.name.toLowerCase().includes(q) || (m.isSelf && _t("me").includes(q));
        const items = [
            {
                key: "q-text",
                icon: "search",
                field: "messages",
                query,
                pick: () => this.commitText(),
            },
        ];
        const authors = this.members.filter(matches).slice(0, MAX_MATCHES);
        const mentioned = authors.filter((m) => m.partner_id);
        const threads = this.subChannels
            .filter((c) => c.displayName.toLowerCase().includes(q))
            .slice(0, MAX_MATCHES);
        const rows = [
            ["author", authors, () => this.addMembers("author", authors)],
            ["mentions", mentioned, () => this.addMembers("mentions", mentioned)],
            [
                "thread",
                threads,
                () =>
                    threads.length === 1
                        ? this.pickThread(threads[0])
                        : this.toggleExpand("q-thread"),
            ],
        ];
        for (const [id, found, pickAll] of rows) {
            if (!found.length) {
                continue;
            }
            const key = `q-${id}`;
            const isExpanded = this.expanded().has(key);
            const isThread = id === "thread";
            items.push({
                key,
                icon: FILTERS.find((f) => f.id === id).icon,
                field: id,
                query,
                isParent: true,
                isExpanded,
                avatars: isThread
                    ? []
                    : found.slice(0, PREVIEW_AVATARS).map((m) => m.persona.avatarUrl),
                pick: pickAll,
            });
            if (isExpanded) {
                items.push(
                    ...found.map((match) => ({
                        key: `${key}-${match.id}`,
                        isChild: true,
                        label: isThread ? match.displayName : match.isSelf ? _t("Me") : match.name,
                        avatarUrl: isThread ? undefined : match.persona.avatarUrl,
                        icon: isThread ? "forum" : undefined,
                        pick: () =>
                            isThread ? this.pickThread(match) : this.addMembers(id, [match]),
                    }))
                );
            }
        }
        return items;
    }

    /** Ids of the people picked in a member dropdown. @param {"author"|"mentions"} section */
    pickedIds(section) {
        const params = this.params;
        return section === "mentions"
            ? new Set(params.mention_partner_ids ?? [])
            : new Set([...(params.author_partner_ids ?? []), ...(params.author_guest_ids ?? [])]);
    }

    /** @param {"author"|"mentions"} section */
    selectMembers(section) {
        return section === "mentions" ? this.members.filter((m) => m.partner_id) : this.members;
    }

    /**
     * @param {"author"|"mentions"} section
     * @param {import("models").ChannelMember} member
     */
    isPicked(section, member) {
        const ids = this.pickedIds(section);
        return section === "mentions" ? ids.has(member.partner_id.id) : ids.has(member.persona.id);
    }

    /**
     * Options of an open member dropdown: me and the latest posters first, then everyone by
     * name, narrowed by its filter.
     *
     * @param {"author"|"mentions"} section
     */
    selectOptions(section) {
        const members = this.selectMembers(section);
        const q = this.selectFilter().trim().toLowerCase();
        const { top, rest } = this.memberOrder;
        const keep = (m) => members.includes(m) && (!q || m.name.toLowerCase().includes(q));
        const first = top.filter(keep);
        const others = rest.filter(keep);
        return [...first, ...others].map((member, index) => ({
            key: `${section}-${member.id}`,
            // a divider between the likely picks and everyone else
            divider: index === first.length && first.length > 0,
            label: member.isSelf ? _t("Me") : member.name,
            avatarUrl: member.persona.avatarUrl,
            checked: this.isPicked(section, member),
            pick: () => this.toggleMember(section, member),
        }));
    }

    /** Panel controls, in keyboard order: people, mentions, contains, date, threads. */
    get panelItems() {
        const params = this.params;
        const items = [];
        for (const section of ["author", "mentions"]) {
            const selected = this.selectMembers(section).filter((m) => this.isPicked(section, m));
            items.push({
                key: `${section}-select`,
                section,
                isSelect: true,
                selected,
                summary: this.selectSummary(selected),
                pick: () => this.openSelect(section),
            });
        }
        const has = hasValues(params.has);
        items.push(
            ...HAS_OPTIONS.map((option) => ({
                key: `contains-${option.id}`,
                section: "contains",
                label: option.name,
                icon: option.icon,
                checked: has.includes(option.id),
                pick: () => this.toggleHas(option.id),
            }))
        );
        const date = params.date;
        const isCustomDate = Boolean(date && !date.preset);
        items.push(
            ...DATE_PRESETS.map((preset) => ({
                key: `date-${preset.id}`,
                section: "date",
                label: preset.name,
                checked: date?.preset === preset.id,
                pick: () => this.toggleDatePreset(preset),
            })),
            {
                key: "date-custom",
                section: "date",
                icon: "calendar_today",
                // once picked, the chip shows the dates
                label: isCustomDate ? dateLabel(date) : _t("Pick dates…"),
                checked: isCustomDate,
                pick: () => this.openCalendar("range"),
            }
        );
        if (this.subChannels.length) {
            items.push(
                {
                    key: "thread-main",
                    section: "thread",
                    label: _t("This channel only"),
                    icon: "tag",
                    checked: Boolean(params.main_only),
                    pick: () => this.toggleMainOnly(),
                },
                ...this.subChannels.map((sub) => ({
                    key: `thread-${sub.id}`,
                    section: "thread",
                    label: sub.displayName,
                    icon: "forum",
                    checked: params.sub_channel_id === sub.id,
                    pick: () => this.toggleThread(sub),
                }))
            );
        }
        return items;
    }

    get panelSections() {
        return FILTERS.filter((f) => f.id !== "thread" || this.subChannels.length).map((f) => ({
            ...f,
            // values of one section are OR-ed, sections are AND-ed
            anyOf: ["author", "mentions", "contains"].includes(f.id),
        }));
    }

    get calendarTitle() {
        if (this.pickingDate() === "range") {
            return this.draftRange()[0] ? _t("Now pick the last day") : _t("Pick the first day");
        }
        return this.pickingDate() === "after"
            ? _t("Messages sent after…")
            : _t("Messages sent before…");
    }

    // Actions ---------------------------------------------------------------

    focusInput() {
        // while a member dropdown is open, the focus stays in it
        if (!this.selectOpen()) {
            this.inputRef()?.focus();
        }
    }

    /** Focus inside the component keeps it open. */
    onFocusIn() {
        this.onFocus();
    }

    /** @param {FocusEvent} ev */
    onFocusOut(ev) {
        // the member dropdowns are rendered outside the component, but belong to it
        if (
            this.rootRef()?.contains(ev.relatedTarget) ||
            ev.relatedTarget?.closest?.(SELECT_MENU)
        ) {
            return;
        }
        this.onBlur();
    }

    closeMenu() {
        this.dismissed.set(true);
        this.panelOpen.set(false);
        this.pickingDate.set(null);
        this.expanded.set(new Set());
        this.activeItem.set(-1);
    }

    /** The toggle at the end of the field. */
    togglePanel() {
        if (this.mode() === "panel") {
            this.closeMenu();
        } else {
            this.panelOpen.set(true);
            this.dismissed.set(false);
            this.pickingDate.set(null);
            this.activeItem.set(-1);
        }
        this.focusInput();
    }

    /** @param {Object} facet */
    onClickFacet(facet) {
        if (facet.id === "text") {
            this.editText();
            return;
        }
        // other facets open the panel, their section highlighted
        this.panelOpen.set(true);
        this.dismissed.set(false);
        this.pickingDate.set(null);
        this.flashSection.set(facet.id);
        // bring the section into view once the panel is drawn
        setTimeout(() =>
            this.inputRef()
                ?.closest(".o-mail-SearchMessageInput")
                ?.querySelector(".o-mail-SearchPanel-section.o-flash")
                ?.scrollIntoView({ block: "nearest", behavior: "smooth" })
        );
        setTimeout(() => {
            if (this.flashSection() === facet.id) {
                this.flashSection.set(null);
            }
        }, 900);
        this.focusInput();
    }

    /**
     * A focused facet: Enter or Space opens it like a click, Backspace or Delete removes it.
     *
     * @param {KeyboardEvent} ev
     * @param {Object} facet
     */
    onKeydownFacet(ev, facet) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.onClickFacet(facet);
        } else if (ev.key === "Backspace" || ev.key === "Delete") {
            ev.preventDefault();
            this.removeFacet(facet);
        }
    }

    /** @param {string} key */
    toggleExpand(key) {
        const expanded = new Set(this.expanded());
        if (expanded.has(key)) {
            expanded.delete(key);
        } else {
            expanded.add(key);
        }
        this.expanded.set(expanded);
        this.focusInput();
    }

    /** Open a member dropdown from the keyboard. @param {"author"|"mentions"} section */
    openSelect(section) {
        this.selectStates[section].open();
    }

    /** @param {"author"|"mentions"} section */
    onSelectOpened(section) {
        this.selectOpen.set(section);
        this.selectFilter.set("");
        if (this.hasUnloadedMembers) {
            this.channel.fetchChannelMembers?.();
        }
        document.querySelector(`${SELECT_MENU} input`)?.focus();
    }

    /**
     * A member dropdown closed: back to the field, or, when the focus left for elsewhere,
     * the whole menu closes.
     *
     * @param {"author"|"mentions"} section
     * @param {boolean} isOpen
     */
    onSelectStateChanged(section, isOpen) {
        if (isOpen || this.selectOpen() !== section) {
            return;
        }
        this.selectOpen.set(null);
        this.selectFilter.set("");
        setTimeout(() => {
            const active = document.activeElement;
            if (!this.rootRef()?.contains(active) || active === document.body) {
                if (active === document.body && this.mode()) {
                    this.focusInput(); // closed with Escape or a pick: stay in the search
                } else {
                    this.onBlur();
                }
            }
        });
    }

    /** @param {InputEvent} ev */
    onSelectFilter(ev) {
        this.selectFilter.set(ev.target.value);
        this.searchMembers(ev.target.value);
    }

    /** Scrolling to the end of a member dropdown loads the next members. @param {Event} ev */
    onSelectScroll(ev) {
        const list = ev.target;
        if (
            this.hasUnloadedMembers &&
            list.scrollTop + list.clientHeight >= list.scrollHeight - 40
        ) {
            this.channel.fetchChannelMembers?.();
        }
    }

    /**
     * Members not loaded yet (big channels) are asked to the server, by name.
     *
     * @param {string} text
     */
    searchMembers(text) {
        clearTimeout(this.memberSearchTimeout);
        const term = text.trim();
        if (term.length < 2 || this.channel?.member_count === this.members.length) {
            return;
        }
        this.memberSearchTimeout = setTimeout(
            () => this.channel.searchChannelMembers?.(term),
            MEMBER_SEARCH_DELAY
        );
    }

    /** The typed text (already searched) becomes the Text facet. */
    commitText({ focus = true } = {}) {
        this.draft.set("");
        this.editingText.set(false);
        this.closeMenu();
        if (focus) {
            this.focusInput();
        }
    }

    /** The Text facet goes back to the input, to change its words. */
    editText() {
        this.textBefore = this.messageSearch.searchTerm();
        this.editingText.set(true);
        this.draft.set(this.textBefore);
        this.panelOpen.set(false);
        this.pickingDate.set(null);
        this.dismissed.set(false);
        this.activeItem.set(0);
        this.focusInput();
    }

    cancelEdit() {
        this.messageSearch.searchTerm.set(this.textBefore);
        this.draft.set("");
        this.editingText.set(false);
        this.focusInput();
    }

    /** A quick row turned the typed name into a filter: the name is no longer searched. */
    dropTypedText() {
        const keep = this.editingText() ? this.textBefore : "";
        this.draft.set("");
        this.editingText.set(false);
        this.messageSearch.searchTerm.set(keep);
    }

    /**
     * @param {"author"|"mentions"} op
     * @param {import("models").ChannelMember[]} members
     */
    addMembers(op, members) {
        if (op === "mentions") {
            const ids = new Set(this.params.mention_partner_ids ?? []);
            members.forEach((m) => ids.add(m.partner_id.id));
            this.messageSearch.setSearchParam("mention_partner_ids", [...ids]);
        } else {
            const partners = new Set(this.params.author_partner_ids ?? []);
            const guests = new Set(this.params.author_guest_ids ?? []);
            members.forEach((m) => (m.partner_id ? partners : guests).add(m.persona.id));
            this.messageSearch.setSearchParam("author_guest_ids", [...guests]);
            this.messageSearch.setSearchParam("author_partner_ids", [...partners]);
        }
        this.dropTypedText();
        this.closeMenu();
        this.focusInput();
    }

    /** @param {import("models").Thread} sub */
    pickThread(sub) {
        this.messageSearch.setSearchParam("main_only", undefined);
        this.messageSearch.setSearchParam("sub_channel_id", sub.id);
        this.dropTypedText();
        this.closeMenu();
        this.focusInput();
    }

    /**
     * Panel chips toggle in place, like filters in the Odoo Filters menu.
     *
     * @param {"author"|"mentions"} op
     * @param {import("models").ChannelMember} member
     */
    toggleMember(op, member) {
        const key =
            op === "mentions"
                ? "mention_partner_ids"
                : member.partner_id
                ? "author_partner_ids"
                : "author_guest_ids";
        const id = op === "mentions" ? member.partner_id.id : member.persona.id;
        const ids = new Set(this.params[key] ?? []);
        if (ids.has(id)) {
            ids.delete(id);
        } else {
            ids.add(id);
        }
        this.messageSearch.setSearchParam(key, [...ids]);
        this.focusInput();
    }

    /** @param {string} id */
    toggleHas(id) {
        const has = new Set(hasValues(this.params.has));
        if (has.has(id)) {
            has.delete(id);
        } else {
            has.add(id);
        }
        this.messageSearch.setSearchParam("has", [...has]);
        this.focusInput();
    }

    /** @param {Object} preset */
    toggleDatePreset(preset) {
        const active = this.params.date?.preset === preset.id;
        this.messageSearch.setSearchParam("date", active ? undefined : presetDate(preset));
        this.focusInput();
    }

    /** @param {import("models").Thread} sub */
    toggleThread(sub) {
        const active = this.params.sub_channel_id === sub.id;
        this.messageSearch.setSearchParam("main_only", undefined);
        this.messageSearch.setSearchParam("sub_channel_id", active ? undefined : sub.id);
        this.focusInput();
    }

    /** Leave the threads out of the search. */
    toggleMainOnly() {
        const active = Boolean(this.params.main_only);
        this.messageSearch.setSearchParam("sub_channel_id", undefined);
        this.messageSearch.setSearchParam("main_only", active ? undefined : true);
        this.focusInput();
    }

    /** @param {"range"|"after"|"before"} op */
    openCalendar(op) {
        this.draftRange.set([null, null]);
        this.pickingDate.set(op);
        this.focusInput();
    }

    closeCalendar() {
        this.pickingDate.set(null);
        this.panelOpen.set(true);
        this.focusInput();
    }

    /** @param {DateTime|[DateTime, DateTime]} value */
    onSelectDate(value) {
        const op = this.pickingDate();
        if (op !== "range") {
            this.messageSearch.setSearchParam("date", {
                [op === "after" ? "start" : "end"]: value,
            });
            this.closeCalendar();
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
        this.messageSearch.setSearchParam("date", { start: from, end: to, range: true });
        this.closeCalendar();
    }

    /** @param {Object} entry */
    applyHistory(entry) {
        this.messageSearch.searchParams.set(historyEntryParams(entry.params));
        this.messageSearch.searchTerm.set(entry.term);
        this.draft.set("");
        this.closeMenu();
        this.focusInput();
    }

    /** @param {number} index */
    removeHistory(index) {
        this.messageSearch.saveHistory(this.messageSearch.history().filter((_, i) => i !== index));
        this.focusInput();
    }

    /** @param {Object} facet */
    removeFacet(facet) {
        facet.remove();
        this.focusInput();
    }

    done() {
        this.closeMenu();
        this.focusInput();
    }

    clearAll() {
        this.draft.set("");
        this.editingText.set(false);
        this.messageSearch.reset();
        this.closeMenu();
        this.dismissed.set(false);
        this.focusInput();
    }

    /** Panel footer: drop the filters, keep the text. */
    clearFilters() {
        const term = this.messageSearch.searchTerm();
        this.messageSearch.clearSearchParams();
        this.messageSearch.searchTerm.set(term);
        this.focusInput();
    }

    // Field events ----------------------------------------------------------

    onFocus() {
        this.focused.set(true);
    }

    onBlur() {
        this.selectOpen.set(null);
        this.selectFilter.set("");
        Object.values(this.selectStates).forEach((state) => state.isOpen && state.close());
        // leaving the field keeps the typed text, as the Text facet
        if (this.draft().trim()) {
            this.commitText({ focus: false });
        } else if (this.editingText()) {
            this.editingText.set(false);
        }
        this.focused.set(false);
        this.panelOpen.set(false);
        this.pickingDate.set(null);
    }

    onClickField() {
        this.dismissed.set(false);
        this.focusInput();
    }

    onInput() {
        // the text is searched as typed; names typed may be members not loaded yet
        this.messageSearch.searchTerm.set(this.draft().trim());
        this.searchMembers(this.draft());
        this.dismissed.set(false);
        this.panelOpen.set(false);
        this.expanded.set(new Set());
        this.activeItem.set(this.draft().trim() ? 0 : -1);
    }

    /** @param {KeyboardEvent} ev */
    onKeydown(ev) {
        const items = this.items;
        if (this.mode() && items.length) {
            const item = items[this.activeItem()];
            // panel chips sit in rows: ← → move between them too
            const inPanel = this.mode() === "panel";
            const next = inPanel ? ["ArrowDown", "ArrowRight"] : ["ArrowDown"];
            const prev = inPanel ? ["ArrowUp", "ArrowLeft"] : ["ArrowUp"];
            if (next.includes(ev.key) || prev.includes(ev.key)) {
                ev.preventDefault();
                const current = this.activeItem();
                const delta = next.includes(ev.key) ? 1 : -1;
                this.activeItem.set(
                    current < 0
                        ? delta > 0
                            ? 0
                            : items.length - 1
                        : (current + delta + items.length) % items.length
                );
                return;
            }
            if ((ev.key === "ArrowRight" || ev.key === "ArrowLeft") && item?.isParent) {
                // → lists a quick row's matches, ← folds them
                if ((ev.key === "ArrowRight") !== item.isExpanded) {
                    ev.preventDefault();
                    this.toggleExpand(item.key);
                }
                return;
            }
            if (ev.key === "Enter" && item) {
                ev.preventDefault();
                item.pick();
                return;
            }
            if (ev.key === "Delete" && item?.remove) {
                // the keyboard way to the ✕ of a recent search
                ev.preventDefault();
                item.remove();
                return;
            }
        }
        if (ev.key === "Enter" && this.draft().trim()) {
            ev.preventDefault();
            this.commitText();
            return;
        }
        if (ev.key === "Backspace" && !this.draft()) {
            // Backspace in an empty field: the Text facet comes back for editing, else the
            // last filter goes.
            const last = this.facets.at(-1);
            if (last?.id === "text") {
                ev.preventDefault();
                this.editText();
            } else {
                last?.remove();
            }
            return;
        }
        if (!this.draft()) {
            this.onKeydownChatter(ev);
        }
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
