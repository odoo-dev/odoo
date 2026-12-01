import { Message } from "@mail/core/common/message";
import { MessageHighlightPlugin } from "@mail/core/common/message_highlight_plugin";
import { MessageSearchPlugin, searchHighlight } from "@mail/core/common/message_search_plugin";
import { useMaybePlugin, useVisible } from "@mail/utils/common/hooks";
import { useAncestors } from "@mail/core/common/ancestor_plugin";

import { Component, markup, signal, t, useOnChange, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { UIPlugin } from "@web/core/ui/ui_plugin";
import { useService } from "@web/core/utils/hooks";

export class MessageCardList extends Component {
    static components = { Message };
    static template = "mail.MessageCardList";

    messageListRef = signal.ref();
    loadMoreRef = signal.ref();

    setup() {
        super.setup();
        this.ancestors = useAncestors({ inMessageCardList: true });
        this.store = useService("mail.store");
        this.messageHighlight = useMaybePlugin(MessageHighlightPlugin);
        this.messageSearch = useMaybePlugin(MessageSearchPlugin);
        this.props = useProps({
            /** POC: result currently stepped to in the conversation search. */
            activeMessage: t.instanceOf(this.store["mail.message"]).optional(),
            emptyText: t.string().optional(),
            loadMore: t.boolean().optional(),
            messages: t.array(t.instanceOf(this.store["mail.message"])),
            mode: t.string(),
            onClickJump: t.function([]).optional(),
            /** POC: replaces the default highlight, e.g. to open the thread holding the message. */
            onJump: t.function().optional(),
            onLoadMoreVisible: t.function([]).optional(),
            showEmpty: t.boolean().optional(),
            thread: t.instanceOf(this.store["mail.thread"]),
        });
        this.ui = usePlugin(UIPlugin);
        useVisible(this.loadMoreRef, (isVisible) => {
            if (isVisible) {
                this.props.onLoadMoreVisible?.();
            }
        });
        // POC: keep the stepped-to result visible in the panel.
        useOnChange(
            () => [this.props.activeMessage],
            (activeMessage) => {
                if (!activeMessage) {
                    return;
                }
                requestAnimationFrame(() =>
                    this.messageListRef()
                        ?.querySelector(`[data-card-message-id="${activeMessage.id}"]`)
                        ?.scrollIntoView({ block: "nearest", behavior: "smooth" })
                );
            },
            { initialRun: false }
        );
    }

    /** PROPOSAL: the reworked result cards, for the conversation search of a channel. */
    get isSearchProposal() {
        return this.props.mode === "search" && Boolean(this.props.thread.channel);
    }

    /**
     * PROPOSAL: heading shown when the place (channel or thread) changes from the previous
     * result, like the channel headers of the results in chat apps.
     *
     * @param {number} index
     */
    placeSectionAt(index) {
        const message = this.props.messages[index];
        const previous = this.props.messages[index - 1];
        const place = message.thread ?? this.props.thread;
        if (previous && (previous.thread ?? this.props.thread).eq(place)) {
            return false;
        }
        const isThread = place.notEq(this.props.thread);
        return { name: place.displayName, isThread };
    }

    /**
     * PROPOSAL: clicking a card selects it like stepping does (the conversation scrolls to
     * it); the Jump button is what leaves for a thread.
     *
     * @param {import("models").Message} message
     */
    selectCard(message) {
        if (!this.messageSearch) {
            return this.onClickJump(message);
        }
        this.messageSearch.activeIndex.set(this.props.messages.indexOf(message));
        this.messageSearch.jumpRequest.set(this.messageSearch.jumpRequest() + 1);
    }

    /** @param {import("models").Message} message */
    highlightedBody(message) {
        return markup(searchHighlight(this.messageSearch?.searchTerm(), message.richBody ?? ""));
    }

    /** @param {import("models").Attachment} attachment */
    fileIcon(attachment) {
        if (attachment.isImage) {
            return "image";
        }
        if (attachment.isPdf) {
            return "picture_as_pdf";
        }
        if (/sheet|excel|csv/.test(attachment.mimetype ?? "")) {
            return "table_chart";
        }
        if (attachment.voice_ids?.length || attachment.mimetype?.startsWith("audio")) {
            return "mic";
        }
        return "description";
    }

    /**
     * The thread (sub-channel) holding the message, when not the searched conversation.
     *
     * @param {import("models").Message} message
     */
    otherThread(message) {
        return message.thread && message.thread.notEq(this.props.thread) ? message.thread : false;
    }

    /** @param {import("models").Message} message */
    jumpLabel(message) {
        const thread = this.otherThread(message);
        return thread
            ? _t("Jump to the thread %(thread)s", { thread: thread.displayName })
            : _t("Jump to the message of %(author)s", { author: message.authorName });
    }

    /** @param {import("models").Message} message */
    threadNote(message) {
        return _t("In the thread %(thread)s: Jump opens it.", {
            thread: this.otherThread(message).displayName,
        });
    }

    /** @param {import("models").Message} message */
    cardLabel(message) {
        return _t("Message of %(author)s, %(date)s", {
            author: message.authorName,
            date: message.dateSimpleWithDay,
        });
    }

    /**
     * Enter or Space on a focused result card selects it, like a click.
     *
     * @param {KeyboardEvent} ev
     * @param {import("models").Message} message
     */
    onKeydownCard(ev, message) {
        if (ev.target === ev.currentTarget && (ev.key === "Enter" || ev.key === " ")) {
            ev.preventDefault();
            this.selectCard(message);
        }
    }

    /**
     * Highlight the given message and scrolls to it. In small mode, the
     * panels are closed beforewards
     *
     * @param {import('@mail/core/common/message_model').Message} message
     */
    async onClickJump(message) {
        this.props.onClickJump?.();
        if (this.ui.isSmall() || this.ancestors.inChatWindow || this.ancestors.inMeetingView) {
            this.ancestors.inActionPanel?.close({ closeAll: true });
            this.ancestors.inMeetingView?.openChat();
        }
        // Give the time for panels to close before scrolling to the message.
        await new Promise((resolve) => setTimeout(() => requestAnimationFrame(resolve)));
        if (this.props.onJump) {
            await this.props.onJump(message);
            return;
        }
        await this.messageHighlight?.highlightMessage(message);
    }

    onClickUnpin(message) {
        (message.channel_id || message.thread)?.messageUnpin(message);
    }

    get emptyText() {
        return this.props.emptyText ?? _t("No messages found");
    }
}
