import { MessageSearchPlugin } from "@mail/core/common/message_search_plugin";

import { Component, computed, usePlugin } from "@odoo/owl";

const { DateTime, Interval } = luxon;

/** Period of the surrounding message search, with a button to remove it. */
export class MessageSearchDateRange extends Component {
    static template = "mail.MessageSearchDateRange";

    messageSearch = usePlugin(MessageSearchPlugin);
    interval = computed(() => {
        const dateRange = this.messageSearch.dateRange();
        return dateRange && Interval.fromDateTimes(dateRange.from, dateRange.to);
    });

    /** @param {Intl.DateTimeFormatOptions} format */
    formatInterval(format) {
        return this.interval().toLocaleString(format);
    }

    text() {
        return this.formatInterval(DateTime.DATE_MED);
    }

    title() {
        return this.formatInterval(DateTime.DATETIME_MED);
    }
}
