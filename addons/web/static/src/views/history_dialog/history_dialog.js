import { Dialog } from "@web/core/dialog/dialog";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { Component, computed, onMounted, markup, useProps, proxy, signal, t } from "@odoo/owl";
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

    // Rendering a diff is expensive, so these are only read once the comparison is displayed.
    comparison = computed(() => {
        const { comparison, diff } = this.state.revision;
        return comparison ?? this.renderDiff(diff, "line-by-line");
    });
    comparisonSplit = computed(() => this.renderDiff(this.state.revision.diff, "side-by-side"));

    setup() {
        useHotkey("ArrowUp", () => this.navigateRevisions("PREV"), { allowRepeat: true });
        useHotkey("ArrowDown", () => this.navigateRevisions("NEXT"), { allowRepeat: true });

        onMounted(() => {
            if (this.props.revisions.length) {
                this.updateCurrentRevision(this.props.revisions[0].revision_id);
            }
        });
    }

    toggleFullscreen = () => {
        this.state.size = this.state.size === "xl" ? "fullscreen" : "xl";
    };

    toggleComparison() {
        this.state.currentView = this.state.currentView === "comparison" ? "content" : "comparison";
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
            this.loadedRevisions.set(revisionId, { content, comparison, diff });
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
    getRevisionDate({ create_date: date }) {
        return date ? DateTime.fromISO(date, { zone: "utc" }).toRelative() : "--";
    }

    getRevisionFullDate({ create_date: date }) {
        return date
            ? DateTime.fromISO(date, { zone: "utc" })
                  .setZone(user.tz || "local")
                  .toFormat("MMM d, yyyy 'at' h:mm:ss a")
            : "--";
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

        const delta = direction === "NEXT" ? 1 : -1;
        const nextRevision =
            revisions[(currentIndex + delta + revisions.length) % revisions.length];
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
