import { Component, onWillStart, proxy, signal, useProps, t } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useAutofocus, useService } from "@web/core/utils/hooks";
import { showPreview } from "@website/utils/misc";

const { DateTime } = luxon;
const DRAFT = "draft";

export class VersionHistoryPanel extends Component {
    static template = "website.VersionHistoryPanel";
    props = useProps({ close: t.function() });

    setup() {
        this.website = useService("website");
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.ui = useService("ui");
        this.DRAFT = DRAFT;
        this.state = proxy({
            versions: [],
            hasDraft: false,
            limit: 0,
            selected: null,
            renamedId: null,
        });
        this.nameRef = useAutofocus({ ref: signal.ref() });
        onWillStart(async () => {
            const history = await this.orm.call("website.version", "get_history", [
                this.website.currentWebsiteId,
            ]);
            this.state.versions = history.versions.map((version) => ({
                ...version,
                date: deserializeDateTime(version.date),
            }));
            this.state.hasDraft = history.has_draft;
            this.state.limit = history.limit;
            this.state.selected =
                this.website.previewVersion ||
                (this.website.isDraftPreview && history.has_draft ? DRAFT : this.liveId);
        });
    }

    /** The last version is the one the visitors see. */
    get liveId() {
        return this.state.versions[0]?.id;
    }

    get days() {
        const days = [];
        for (const version of this.state.versions) {
            const label = this.formatDay(version.date);
            if (days.at(-1)?.label !== label) {
                days.push({ label, versions: [] });
            }
            days.at(-1).versions.push(version);
        }
        return days;
    }

    formatDay(date) {
        const today = DateTime.local().startOf("day");
        const days = today.diff(date.startOf("day"), "days").days;
        if (days < 1) {
            return _t("Today");
        }
        return days < 2 ? _t("Yesterday") : date.toLocaleString(DateTime.DATE_FULL);
    }

    formatTime(date) {
        return date.toLocaleString(DateTime.TIME_SIMPLE);
    }

    formatDateTime(date) {
        return formatDateTime(date);
    }

    getChangeLabel(change) {
        return { theme: _t("Theme"), menu: _t("Menu") }[change.type] || change.name;
    }

    /**
     * @param {number|"draft"} selected
     * @param {string} [href] the page to show, the current one by default
     */
    select(selected, href = this.website.contentWindow.location.href) {
        this.state.selected = selected;
        this.state.renamedId = null;
        const contentWindow = this.website.contentWindow;
        this.ui.block();
        contentWindow.frameElement.addEventListener("load", () => this.ui.unblock(), {
            once: true,
        });
        showPreview(contentWindow, {
            href,
            draft: selected === DRAFT,
            version: selected !== DRAFT && selected !== this.liveId && selected,
        });
    }

    async rename(version, name) {
        this.state.renamedId = null;
        name = name.trim();
        if (name !== (version.name || "")) {
            await this.orm.write("website.version", [version.id], { name });
            version.name = name;
        }
    }

    onNameKeydown(ev, version) {
        if (ev.key === "Enter") {
            ev.target.blur();
        } else if (ev.key === "Escape") {
            ev.stopPropagation();
            ev.target.value = version.name || "";
            ev.target.blur();
        }
    }

    restore(version) {
        const date = this.formatDateTime(version.date);
        this.dialog.add(ConfirmationDialog, {
            title: _t("Restore this version?"),
            body: [
                this.state.hasDraft
                    ? _t("Your draft will be replaced by the version of %(date)s.", { date })
                    : _t("The version of %(date)s will be restored as your draft.", { date }),
                _t("Your visitors keep seeing the live website until you publish the draft."),
                _t(
                    "Only the design is restored: the pages, the theme and the menu. The content of your records, like products or blog posts, is not changed."
                ),
            ].join(" "),
            confirmLabel: _t("Restore as draft"),
            cancelLabel: _t("Cancel"),
            confirm: async () => {
                await this.orm.call("website.version", "restore", [[version.id]]);
                this.select(DRAFT);
                this.notification.add(
                    _t("The version is restored as your draft. Publish the draft to make it live."),
                    { type: "success" }
                );
                this.props.close();
            },
            cancel: () => {},
        });
    }

    close() {
        if (this.state.selected !== DRAFT && this.state.selected !== this.liveId) {
            this.select(this.liveId);
        }
        this.props.close();
    }
}
