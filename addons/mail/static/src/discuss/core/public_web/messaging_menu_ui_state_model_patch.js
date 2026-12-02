import { MessagingMenuUIState } from "@mail/core/public_web/messaging_menu/messaging_menu_ui_state_model";

import { patch } from "@web/core/utils/patch";

/** Whether `channel` still belongs to `tab`, so that selecting the tab can re-open it. */
function canReopenInTab(channel, tab) {
    return (
        channel?.primaryMessagingMenuTab?.eq(tab) &&
        (channel.self_member_id?.is_pinned || channel.isLocallyPinned)
    );
}

const messagingMenuUIStateModelPatch = {
    selectTab(tab) {
        super.selectTab(tab);
        if (this.id !== "discuss.sidebar") {
            return;
        }
        const discuss = this.store.discuss;
        const channelId = this.store.env.services.ui.isSmall
            ? undefined
            : discuss.lastChannelIdByTabId[tab.id];
        const channel = channelId && this.store["discuss.channel"].get(channelId);
        if (canReopenInTab(channel, tab)) {
            channel.setAsDiscussThread();
            return;
        }
        discuss.thread = null;
        discuss.setActiveURL(`discuss.tab_${tab.id}`);
        if (channelId && !channel) {
            this._openLastChannelOfTab(tab, channelId);
        }
    },
    /** Open the last channel of `tab` once fetched, unless the user moved on meanwhile. */
    async _openLastChannelOfTab(tab, channelId) {
        const channel = await this.store["discuss.channel"].getOrFetch(channelId);
        if (canReopenInTab(channel, tab) && this.activeTab?.eq(tab) && !this.store.discuss.thread) {
            channel.setAsDiscussThread();
        }
    },
    _isReadyForInitialLoad() {
        if (this.id === "discuss.sidebar") {
            // Defer until the thread has been restored from the URL/action, so a channel
            // in the URL doesn't load the default tab (chat) before settling on another
            // one.
            return this.store.discuss.hasRestoredThread;
        }
        return super._isReadyForInitialLoad();
    },
};
patch(MessagingMenuUIState.prototype, messagingMenuUIStateModelPatch);
