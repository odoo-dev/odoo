import { Dialog } from "@web/core/dialog/dialog";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { Component, onMounted, markup, useProps, proxy, signal, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { cookie } from "@web/core/browser/cookie";
import { loadBundle } from "@web/core/assets";
import { KeepLast } from "@web/core/utils/concurrency";
import { scrollTo } from "@web/core/utils/scrolling";

const { DateTime } = luxon;

export class HistoryDialog extends Component {
    static template = "web.HistoryDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
        // Revisions are ordered newest first. The loader returns the content and its comparison.
        revisions: t.array(),
        loadRevision: t.function(),
        restoreRequested: t.function().optional(),
        title: t.string().optional(_t("History")),
        noContentHelper: t.any().optional(),
        enableSplit: t.boolean().optional(false),
        slots: t.object().optional(),
    });

    listboxRef = signal.ref();
    revisionLoader = new KeepLast();
    loadedRevisions = new Map();

    state = proxy({
        currentView: "content", // "content" or "comparison"
        isComparisonSplit: false, // true for side-by-side, false for unified diff
        revision: null,
        revisionId: null,
        isLoading: true,
        size: "xl",
        mobileActiveTab: "revisions",
    });

    setup() {
        this.toggleFullscreen = this.toggleFullscreen.bind(this);

        useHotkey("ArrowUp", () => this.navigateRevisions("PREV"), { allowRepeat: true });
        useHotkey("ArrowDown", () => this.navigateRevisions("NEXT"), { allowRepeat: true });

        onMounted(() => {
            if (this.props.revisions.length) {
                this.updateCurrentRevision(this.props.revisions[0].revision_id);
            }
        });
    }

    toggleFullscreen() {
        this.state.size = this.state.size === "xl" ? "fullscreen" : "xl";
    }

    toggleComparison() {
        this.state.currentView = this.state.currentView === "comparison" ? "content" : "comparison";
    }

    setComparisonUnified() {
        this.state.isComparisonSplit = false;
    }

    setComparisonSplit() {
        this.state.isComparisonSplit = true;
    }

    setMobileTab(tab) {
        this.state.mobileActiveTab = tab;
    }

    onRevisionKeydown(revisionId, ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.updateCurrentRevision(revisionId);
        }
    }

    async updateCurrentRevision(revisionId) {
        if (this.state.revisionId === revisionId && this.state.revision) {
            return;
        }
        this.state.isLoading = true;
        this.state.revisionId = revisionId;
        this.state.revision = null;
        const revision = await this.revisionLoader.add(this.loadRevision(revisionId));
        this.state.revision = revision;
        this.state.mobileActiveTab = "content";
        this.state.isLoading = false;
    }

    async loadRevision(revisionId) {
        if (!this.loadedRevisions.has(revisionId)) {
            const { content, comparison, diff } = await this.props.loadRevision(revisionId);
            if (diff) {
                await loadBundle("web.assets_history_diff");
            }
            this.loadedRevisions.set(revisionId, {
                content,
                comparison: comparison ?? this.renderDiff(diff, "line-by-line"),
                comparisonSplit: this.props.enableSplit
                    ? this.renderDiff(diff, "side-by-side")
                    : "",
            });
        }
        return this.loadedRevisions.get(revisionId);
    }

    renderDiff(diff, outputFormat) {
        if (!diff) {
            return "";
        }
        const colorScheme = cookie.get("color_scheme") === "dark" ? "dark" : "light";
        return markup(
            globalThis.Diff2Html.html(diff, {
                drawFileList: false,
                matching: "lines",
                outputFormat,
                colorScheme,
            })
        );
    }

    get isMobileActiveTab() {
        return (tab) => this.state.mobileActiveTab === tab;
    }

    get userTZ() {
        return user.tz || "local";
    }

    async _onRestoreRevisionClick() {
        if (!this.state.isLoading && this.canRestore) {
            await this.props.restoreRequested(
                this.state.revisionId,
                this.state.revision.content,
                this.props.close
            );
        }
    }

    /**
     * Getters
     **/
    getRevisionDate(revision) {
        if (!revision || !revision["create_date"]) {
            return "--";
        }
        const revisionDate = DateTime.fromISO(revision["create_date"], { zone: "utc" }).setZone(
            this.userTZ
        );
        const now = DateTime.now().setZone(this.userTZ);
        const diffInMinutes = now.diff(revisionDate, "minutes").minutes;
        const diffInHours = now.diff(revisionDate, "hours").hours;

        if (diffInMinutes < 1 && diffInMinutes >= 0) {
            return "Just now";
        }

        if (diffInMinutes < 60 && diffInMinutes >= 1) {
            const minutes = Math.floor(diffInMinutes);
            return `${minutes} minute${minutes > 1 ? "s" : ""} ago`;
        }

        if (diffInHours < 24 && revisionDate.hasSame(now, "day")) {
            const hours = Math.floor(diffInHours);
            return `${hours} hour${hours > 1 ? "s" : ""} ago`;
        }

        if (revisionDate.hasSame(now, "day")) {
            return `Today at ${revisionDate.toFormat("h:mm a")}`;
        }

        if (revisionDate.plus({ days: 1 }).hasSame(now, "day")) {
            return `Yesterday at ${revisionDate.toFormat("h:mm a")}`;
        }

        if (revisionDate.hasSame(now, "year")) {
            return revisionDate.toFormat("MMM d 'at' h:mm a");
        }

        return revisionDate.toFormat("MMM d, yyyy");
    }

    getRevisionFullDate(revision) {
        if (!revision || !revision["create_date"]) {
            return "--";
        }
        const revisionDate = DateTime.fromISO(revision["create_date"], { zone: "utc" }).setZone(
            this.userTZ
        );
        return revisionDate.toFormat("MMM d, yyyy 'at' h:mm:ss a");
    }

    isRevisionSelected(revision) {
        return this.currentRevision?.revision_id === revision.revision_id;
    }

    navigateRevisions(direction) {
        const { revisions } = this.props;
        if (!revisions.length) {
            return;
        }
        const currentIndex = revisions.findIndex(
            (rev) => rev.revision_id === this.state.revisionId
        );

        if (currentIndex === -1) {
            this.updateCurrentRevision(revisions[0].revision_id);
            return;
        }

        let nextIndex;
        if (direction === "NEXT") {
            nextIndex = currentIndex < revisions.length - 1 ? currentIndex + 1 : 0;
        } else if (direction === "PREV") {
            nextIndex = currentIndex > 0 ? currentIndex - 1 : revisions.length - 1;
        }

        const nextRevision = revisions[nextIndex];
        this.updateCurrentRevision(nextRevision.revision_id);

        const el = this.listboxRef();
        if (el) {
            const revisionElement = el.querySelector(
                `[data-revision-id="${nextRevision.revision_id}"]`
            );
            if (revisionElement) {
                revisionElement.focus();
                scrollTo(revisionElement, { scrollable: el });
            }
        }
    }

    getRevisionClasses(revision) {
        const { revisions } = this.props;
        return {
            selected: this.isRevisionSelected(revision),
            targeted: revisions.indexOf(revision) < revisions.indexOf(this.currentRevision),
        };
    }
    getRevisionAuthorAvatar(revision) {
        return `/web/image/res.users/${revision.create_uid}/avatar_128`;
    }

    get currentRevision() {
        const { revisions } = this.props;
        return (
            revisions.find((revision) => revision.revision_id === this.state.revisionId) ||
            revisions[0]
        );
    }

    get canRestore() {
        return this.props.restoreRequested && this.currentRevision !== this.props.revisions[0];
    }
}
