import { StorePlugin } from "@mail/core/common/store_plugin";
import { Thread } from "@mail/core/common/thread_model";
import { useMaybePlugin } from "@mail/utils/common/hooks";
import { getInnerHtml } from "@mail/utils/common/html";
import { SearchStatePlugin } from "@mail/utils/common/search_state_plugin";

import { computed, signal, t, useConfig, usePlugin } from "@odoo/owl";

import { serializeDateTime } from "@web/core/l10n/dates";
import { createDocumentFragmentFromContent } from "@web/core/utils/html";
import { escapeRegExp } from "@web/core/utils/strings";

export const HIGHLIGHT_CLASS = "o-mail-Message-searchHighlight";

/**
 * @param {string} searchTerm
 * @param {string} target
 */
export function searchHighlight(searchTerm, target) {
    if (!searchTerm) {
        return target;
    }
    const validTerms = searchTerm.split(" ").filter(Boolean);
    if (!validTerms.length) {
        return target;
    }
    const htmlDoc = createDocumentFragmentFromContent(target);
    for (const term of validTerms) {
        const regexp = new RegExp(`(${escapeRegExp(term)})`, "gi");
        // Special handling for '
        // Note: browsers use XPath 1.0, so uses concat() rather than ||
        const split = term.toLowerCase().split("'");
        let lowercase = split.map((s) => `'${s}'`).join(', "\'", ');
        let uppercase = lowercase.toUpperCase();
        if (split.length > 1) {
            lowercase = `concat(${lowercase})`;
            uppercase = `concat(${uppercase})`;
        }
        const matchs = htmlDoc.evaluate(
            `//*[text()[contains(translate(., ${uppercase}, ${lowercase}), ${lowercase})]]`, // Equivalent to `.toLowerCase()` on all searched chars
            htmlDoc,
            null,
            XPathResult.ORDERED_NODE_SNAPSHOT_TYPE
        );
        for (let i = 0; i < matchs.snapshotLength; i++) {
            const element = matchs.snapshotItem(i);
            const newNode = [];
            for (const node of element.childNodes) {
                const match = node.textContent.match(regexp);
                if (node.nodeType === Node.TEXT_NODE && match?.length > 0) {
                    let curIndex = 0;
                    for (const match of node.textContent.matchAll(regexp)) {
                        const start = htmlDoc.createTextNode(
                            node.textContent.slice(curIndex, match.index)
                        );
                        newNode.push(start);
                        const span = htmlDoc.createElement("span");
                        span.setAttribute("class", HIGHLIGHT_CLASS);
                        span.textContent = match[0];
                        newNode.push(span);
                        curIndex = match.index + match[0].length;
                    }
                    const end = htmlDoc.createTextNode(node.textContent.slice(curIndex));
                    newNode.push(end);
                } else {
                    newNode.push(node);
                }
            }
            element.replaceChildren(...newNode);
        }
    }
    return getInnerHtml(htmlDoc.body);
}

/**
 * Returns a function highlighting the term of the surrounding message search,
 * if any, in the given text.
 *
 * @returns {(text: string) => string}
 */
export function useSearchHighlight() {
    const messageSearch = useMaybePlugin(MessageSearchPlugin);
    return (text) => searchHighlight(messageSearch?.searchTerm(), text);
}

/**
 * Searches messages in a thread by term and message type.
 * Config:
 * - `thread`: function returning the thread to search.
 */
export class MessageSearchPlugin extends SearchStatePlugin {
    /** POC: index of the result the user stepped to with ‹ › / Enter, -1 when none. */
    activeIndex = signal(-1);
    deps = computed(() => [this.searchFilter(), JSON.stringify(this.searchParams())]);
    fetch = this.fetchMessages.bind(this);
    /** @type {import("@odoo/owl").Signal<boolean>} */
    hasMore = signal(false);
    hasSearchParams = computed(() => {
        const p = this.searchParams();
        return Boolean(
            p.author_partner_ids?.length ||
                p.author_guest_ids?.length ||
                p.date ||
                p.has?.length ||
                p.mention_partner_ids?.length ||
                p.main_only ||
                p.sub_channel_id
        );
    });
    isActive = computed(
        () => !!this.searchTerm() || this.searchFilter() !== undefined || this.hasSearchParams()
    );
    /**
     * POC: state of the conversation filters. Keys: author_partner_ids, author_guest_ids,
     * date ({ preset?, start, end } as local luxon dates), has, mention_partner_ids,
     * sub_channel_id, main_only (leave the threads out), order.
     * See {@link searchParamsPayload} for what is sent to the server.
     */
    searchParams = signal({});
    loadMoreBeforeMessageId;
    /** @type {import("@odoo/owl").Signal<import("@mail/core/common/message_model").Message[]>} */
    messages = signal([]);
    /** @type {import("@odoo/owl").Signal<boolean>} */
    searched = signal(false);
    /** @type {import("@odoo/owl").Signal<string | undefined>} */
    searchFilter = signal(undefined);
    searchId = 0;
    store = usePlugin(StorePlugin);
    thread = useConfig("thread", t.function([], t.instanceOf(Thread).optional()));

    /** @param {string} term */
    async fetchMessages(term) {
        term = term.trim();
        if (!term && this.searchFilter() === undefined && !this.hasSearchParams()) {
            this.searching.set(false);
            this.searched.set(false);
            this.messages.set([]);
            this.hasMore.set(false);
            this.loadMoreBeforeMessageId = undefined;
            return;
        }
        const before = this.loadMoreBeforeMessageId;
        this.loadMoreBeforeMessageId = undefined;
        const currentSearchId = ++this.searchId;
        this.loadingMore.set(before !== undefined);
        const isChannel = Boolean(this.thread()?.channel);
        const ascending = isChannel && this.searchParams().order === "asc";
        const payload = isChannel ? this.searchParamsPayload() : undefined;
        if (ascending && before !== undefined) {
            payload.after_id = before; // PROPOSAL: "Oldest first" pages forward
        }
        const data = await this.store.searchMessagesInThread(
            term,
            this.thread(),
            ascending ? false : before ?? false,
            this.searchFilter(),
            payload
        );
        if (data && isChannel) {
            data.messages = [...data.messages].sort((m1, m2) =>
                ascending ? m1.id - m2.id : m2.id - m1.id
            );
        }
        if (!data || currentSearchId !== this.searchId) {
            return; // Search was cleared or superseded during request.
        }
        this.loadingMore.set(false);
        this.searched.set(true);
        this.hasMore.set(data.loadMore);
        if (before !== undefined) {
            this.messages.set([...this.messages(), ...data.messages]);
            if (this.pendingStep) {
                // PROPOSAL: the user stepped past the last loaded result, move on now.
                this.pendingStep = false;
                if (data.messages.length) {
                    this.activeIndex.set(this.activeIndex() + 1);
                    this.jumpRequest.set(this.jumpRequest() + 1);
                }
            }
        } else {
            this.activeIndex.set(-1);
            this.wrapped.set(false);
            this.messages.set(data.messages);
            if (!data.messages.length) {
                return false;
            }
        }
    }

    /** PROPOSAL: id after which the next page starts, in the current sort order. */
    nextPageCursor() {
        const ids = this.messages().map((m) => m.id);
        return this.searchParams().order === "asc" ? Math.max(...ids) : Math.min(...ids);
    }

    /** @param {number} beforeMessageId */
    loadMore(beforeMessageId) {
        this.loadMoreBeforeMessageId = beforeMessageId;
        this.run();
    }

    /** POC: incremented on each step, so the result list jumps even when the index is unchanged. */
    jumpRequest = signal(0);
    /** The last step went from the last result back to the first one. */
    wrapped = signal(false);

    /** PROPOSAL: true while the next page is fetched because of a step or a scroll. */
    loadingMore = signal(false);
    pendingStep = false;

    /**
     * Move to the next (+1, older) or previous (-1, newer) result. PROPOSAL: past the last
     * loaded result, the next page is loaded first; it only wraps once everything is loaded.
     *
     * @param {1|-1} delta
     */
    step(delta) {
        const count = this.messages().length;
        if (!count) {
            return;
        }
        const current = this.activeIndex();
        if (delta > 0 && current === count - 1 && this.hasMore()) {
            if (!this.pendingStep) {
                this.pendingStep = true;
                this.loadMore(this.nextPageCursor());
            }
            return;
        }
        const next =
            current === -1 ? (delta > 0 ? 0 : count - 1) : (current + delta + count) % count;
        // past the last result, the search starts over from the first one: say so
        this.wrapped.set(current !== -1 && delta > 0 && next < current);
        this.activeIndex.set(next);
        this.jumpRequest.set(this.jumpRequest() + 1);
    }

    /**
     * POC: update one conversation filter (undefined/false/[] removes it).
     *
     * @param {string} key
     * @param {any} value
     */
    setSearchParam(key, value) {
        this.searchParams.set({ ...this.searchParams(), [key]: value });
    }

    clearSearchParams() {
        if (Object.keys(this.searchParams()).length) {
            this.searchParams.set({});
        }
    }

    /**
     * POC: `search_params` sent to `_message_fetch`. Threads of a channel are searched unless
     * `main_only`; picked days become UTC datetimes covering whole days in the user's timezone.
     */
    searchParamsPayload() {
        const { date, order, main_only, ...params } = this.searchParams();
        return {
            ...params,
            ...(order && { order }),
            include_sub_channels: !main_only,
            ...(date?.start && { date_from: serializeDateTime(date.start.startOf("day")) }),
            ...(date?.end && { date_to: serializeDateTime(date.end.endOf("day")) }),
        };
    }

    // Recent searches --------------------------------------------------------
    // PROPOSAL: kept per user and conversation in the browser (localStorage), 5 at most, so
    // people sharing a computer don't see each other's searches. A search is
    // recorded once it is used (stepping to or opening a result), so half-typed terms don't
    // pile up. Date presets are stored by name, so "Last 7 days" stays relative.

    history = signal([]);

    get historyKey() {
        const thread = this.thread();
        const self = this.store.self_user
            ? `user,${this.store.self_user.id}`
            : `guest,${this.store.self_guest?.id}`;
        return thread && `mail.SearchMessageHistory.${self}.${thread.model},${thread.id}`;
    }

    loadHistory() {
        try {
            this.history.set(JSON.parse(localStorage.getItem(this.historyKey)) || []);
        } catch {
            this.history.set([]);
        }
    }

    /** @param {Object[]} entries */
    saveHistory(entries) {
        this.history.set(entries);
        try {
            localStorage.setItem(this.historyKey, JSON.stringify(entries));
        } catch {
            // storage unavailable (private mode...): history lives until the panel closes
        }
    }

    recordHistory() {
        const term = this.searchTerm().trim();
        const { date, ...rest } = this.searchParams();
        const params = Object.fromEntries(
            Object.entries(rest).filter(
                ([, v]) => v !== undefined && v !== false && !(Array.isArray(v) && !v.length)
            )
        );
        if (date) {
            params.date = date.preset
                ? { preset: date.preset }
                : { start: date.start?.toISODate(), end: date.end?.toISODate(), range: date.range };
        }
        if (!term && !Object.keys(params).length) {
            return;
        }
        const key = JSON.stringify({ term, params });
        const others = this.history().filter(
            (e) => JSON.stringify({ term: e.term, params: e.params }) !== key
        );
        this.saveHistory([{ term, params, at: Date.now() }, ...others].slice(0, 5));
    }

    reset() {
        this.searchId++;
        super.reset();
        this.activeIndex.set(-1);
        this.wrapped.set(false);
        this.clearSearchParams();
        this.searchFilter.set(undefined);
        this.messages.set([]);
        this.searched.set(false);
        this.hasMore.set(false);
        this.loadMoreBeforeMessageId = undefined;
    }
}
