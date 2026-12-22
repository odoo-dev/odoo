import { Component, markup, onWillStart, t, usePlugin, useProps } from "@odoo/owl";
import { HtmlViewer } from "@html_editor/components/html_viewer/html_viewer";
import { READONLY_MAIN_EMBEDDINGS } from "@html_editor/others/embedded_components/embedding_sets";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { useService } from "@web/core/utils/hooks";
import { htmlReplaceAll } from "@web/core/utils/html";
import { HistoryDialog as WebHistoryDialog } from "@web/views/history_dialog/history_dialog";

export class HistoryDialog extends Component {
    static template = "html_editor.HistoryDialog";
    static components = { HtmlViewer, WebHistoryDialog };
    props = useProps({
        recordId: t.number(),
        recordModel: t.string(),
        close: t.function(),
        restoreRequested: t.function(),
        historyMetadata: t.array(),
        versionedFieldName: t.string(),
        title: t.string().optional(),
        noContentHelper: t.any().optional(),
        embeddedComponents: t.array().optional([...READONLY_MAIN_EMBEDDINGS]),
    });

    orm = useService("orm");
    debugMode = usePlugin(DebugModePlugin);

    setup() {
        onWillStart(async () => {
            let revisionId = -1;
            this.revisions = this.props.historyMetadata.map((metadata) => {
                const revision = { ...metadata, revision_id: revisionId };
                revisionId = metadata.revision_id;
                return revision;
            });
            const [record] = await this.orm.read(
                this.props.recordModel,
                [this.props.recordId],
                ["create_date", "create_uid"]
            );
            this.revisions.push({
                revision_id: revisionId,
                create_date: record.create_date && deserializeDateTime(record.create_date).toISO(),
                create_uid: record.create_uid?.[0],
                create_user_name: record.create_uid?.[1],
            });
        });
    }

    async loadRevision(revisionId) {
        const { recordId, recordModel, versionedFieldName } = this.props;
        if (revisionId === -1) {
            const [record] = await this.orm.read(recordModel, [recordId], [versionedFieldName]);
            const content = record?.[versionedFieldName];
            return { content: content ? this.removeExternalBlocks(content) : "" };
        }
        const args = [recordId, versionedFieldName, revisionId];
        const [content, comparison, diff] = await Promise.all([
            this.orm.call(recordModel, "html_field_history_get_content_at_revision", args),
            this.orm.call(recordModel, "html_field_history_get_comparison_at_revision", args),
            this.debugMode.isActive()
                ? this.orm.call(
                      recordModel,
                      "html_field_history_get_unified_diff_at_revision",
                      args
                  )
                : "",
        ]);
        return {
            content: this.removeExternalBlocks(content),
            comparison: this.removeExternalBlocks(comparison),
            diff: diff.replace(/^\s*[\r\n]/gm, ""),
        };
    }

    restoreRevision(revisionId, content, close) {
        return this.props.restoreRequested(content, close);
    }

    removeExternalBlocks(html) {
        const filteringRegex = /<[a-z ]+data-embedded="(?:(?!<).)+<\/[a-z]+>/gim;
        const placeholderHtml = markup`<div class="embedded-history-dialog-placeholder d-flex align-items-center justify-content-center gap-2 p-4 my-2 bg-100 rounded text-muted fw-medium small">${_t(
            "Dynamic element"
        )}</div>`;
        return htmlReplaceAll(markup(html), filteringRegex, () => placeholderHtml);
    }
}
