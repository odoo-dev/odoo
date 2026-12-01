import { Component, t, useOnChange, usePlugin, useProps } from "@odoo/owl";
import { MessageCardList } from "./message_card_list";
import { MessageHighlightPlugin } from "@mail/core/common/message_highlight_plugin";
import { MessageSearchPlugin } from "@mail/core/common/message_search_plugin";
import { facetTitle, getSearchMessageFacets } from "@mail/core/common/search_message_filters";
import { useMaybePlugin } from "@mail/utils/common/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const SORT_OPTIONS = [
    { id: undefined, name: _t("Newest first") },
    { id: "asc", name: _t("Oldest first") },
];

export class SearchMessageResult extends Component {
    static template = "mail.SearchMessageResult";
    static components = { Dropdown, DropdownItem, MessageCardList };

    setup() {
        super.setup(...arguments);
        this.store = useService("mail.store");
        this.messageSearch = usePlugin(MessageSearchPlugin);
        this.messageHighlight = useMaybePlugin(MessageHighlightPlugin);
        this.props = useProps({
            onClickJump: t.function([]).optional(),
            thread: t.instanceOf(this.store["mail.thread"]),
        });
        this.SORT_OPTIONS = SORT_OPTIONS;
        // PROPOSAL: tokens and recent searches name people, which needs the members.
        const channel = this.props.thread.channel;
        if (channel && !channel.areAllMembersLoaded) {
            channel.fetchChannelMembers();
        }
        // POC: step through the results without closing the panel.
        useOnChange(
            () => [this.messageSearch.jumpRequest()],
            () => {
                this.messageSearch.recordHistory();
                const message = this.activeMessage;
                // Stepping never leaves the conversation: a result from a thread is only
                // selected; opening the thread takes its Jump button.
                if (message?.thread && message.thread.notEq(this.props.thread)) {
                    return;
                }
                this.jumpTo(message);
            },
            { initialRun: false }
        );
    }

    get activeMessage() {
        return this.messageSearch.messages()[this.messageSearch.activeIndex()];
    }

    get sortName() {
        return SORT_OPTIONS.find((o) => o.id === this.messageSearch.searchParams().order).name;
    }

    /** @param {string|undefined} order */
    setSort(order) {
        this.messageSearch.setSearchParam("order", order);
    }

    get total() {
        const count = this.messageSearch.messages().length;
        return this.messageSearch.hasMore() ? `${count}+` : `${count}`;
    }

    get countText() {
        if (this.isUpdating) {
            return _t("Searching…");
        }
        const count = this.messageSearch.messages().length;
        return count === 1 && !this.messageSearch.hasMore()
            ? _t("1 result")
            : _t("%(total)s results", { total: this.total });
    }

    get positionText() {
        const index = this.messageSearch.activeIndex();
        if (index === -1) {
            return "";
        }
        if (this.messageSearch.wrapped()) {
            return _t("Back to the first result, 1 of %(total)s", { total: this.total });
        }
        return _t("%(index)s of %(total)s", { index: index + 1, total: this.total });
    }

    /** A new query is running (not the next page of the current one). */
    get isUpdating() {
        return this.messageSearch.loading() && !this.messageSearch.loadingMore();
    }

    get noResults() {
        return (
            this.messageSearch.searched() &&
            !this.messageSearch.messages().length &&
            !this.messageSearch.loading()
        );
    }

    get hintText() {
        return _t("Find messages, files and links in %(threadName)s.", {
            threadName: this.props.thread.displayName,
        });
    }

    /** What the search is made of, each removable from the no-results state. */
    get facets() {
        return getSearchMessageFacets(this.messageSearch, this.props.thread.channel);
    }

    /** @param {Object} facet */
    facetTitle(facet) {
        return facetTitle(facet);
    }

    /** @param {Object} facet */
    removeFacetLabel(facet) {
        return _t("Remove the filter %(filter)s", { filter: facetTitle(facet) });
    }

    /** @param {import("models").Message} [message] */
    async jumpTo(message) {
        if (!message) {
            return;
        }
        if (message.thread && message.thread.notEq(this.props.thread)) {
            // Result found in a thread (sub-channel): open it on that message.
            message.thread.highlightMessage = message;
            message.thread.channel?.open({ focus: true });
            return;
        }
        await this.messageHighlight?.highlightMessage(message);
    }

    /** @param {import("models").Message} message */
    onJumpCard(message) {
        this.messageSearch.recordHistory();
        this.messageSearch.activeIndex.set(
            this.messageSearch.messages().findIndex((m) => m.eq(message))
        );
        return this.jumpTo(message);
    }

    get MESSAGE_FOUND() {
        const count = this.messageSearch.messages().length;
        if (count === 0) {
            return false;
        }
        if (count === 1) {
            return _t("1 message found");
        }
        if (this.messageSearch.hasMore()) {
            return _t(
                "Showing the first %(count)s messages found. Narrow your search or scroll to see more.",
                { count }
            );
        }
        return _t("%s messages found", count);
    }

    onLoadMoreVisible() {
        if (!this.messageSearch.messages()?.length) {
            return;
        }
        this.messageSearch.loadMore(this.messageSearch.nextPageCursor());
    }
}
