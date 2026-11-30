import { Store } from "@mail/core/common/store_plugin";
import { fields } from "@mail/model/misc";
import { useSequential } from "@mail/utils/common/hooks";
import { normalize } from "@web/core/l10n/utils";
import { rpc } from "@web/core/network/rpc";

import { patch } from "@web/core/utils/patch";

/** @type {import("models").Store} */
const StorePatch = {
    setup() {
        super.setup(...arguments);
        this.hasHiddenChannelsFetcher = this.makeCachedFetchData("has_hidden_channels");
        this.fetchSsearchConversationsSequential = useSequential();
        this.hasSearchedConversationsWithoutTerm = false;
        this.fetchMostPopularChannelsFetcher = this.makeCachedFetchData(
            "/mail/messaging_menu/get_most_popular_channels"
        );
        this.most_popular_channels = fields.Many("discuss.channel");
    },
    /** @param {string} searchValue */
    async searchConversations(searchValue) {
        if (!searchValue && this.hasSearchedConversationsWithoutTerm) {
            return; // the bus keeps the conversations of the first search up to date
        }
        const data = await this.fetchSsearchConversationsSequential(async () => {
            const params = { term: searchValue };
            const knownChannelIds = this.getSearchKnownChannelIds(searchValue);
            if (knownChannelIds.length) {
                params.known_channel_ids = knownChannelIds;
            }
            const data = await rpc("/discuss/search", params);
            return data;
        });
        if (data && !searchValue) {
            this.hasSearchedConversationsWithoutTerm = true; // superseded calls resolve without data
        }
        this.insert(data);
    },
    /**
     * Ids of the channels matching `searchValue` that the server doesn't need to send again: the
     * bus keeps the fully loaded channels of the user up to date.
     *
     * @param {string} searchValue
     * @returns {number[]}
     */
    getSearchKnownChannelIds(searchValue) {
        const term = normalize(searchValue);
        return [...this["discuss.channel"].records.values()]
            .filter(
                (channel) =>
                    channel.fetchChannelInfoState === "fetched" &&
                    channel.self_member_id &&
                    channel.channel_type !== "chat" && // chats are not searched
                    normalize(channel.displayName || "").includes(term)
            )
            .map((channel) => channel.id);
    },
};
patch(Store.prototype, StorePatch);
