import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { getRecordDomain } from "@html_editor/main/media/media_manager/domain_helper";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { loadImage } from "@html_editor/utils/image_processing";
import {
    getBaseResId,
    getMediaManagerDialogProps,
    MediaManagerDialog,
} from "./media_manager_dialog";

/**
 * @typedef {((recordInfo: Object) => Array|undefined)[]} media_manager_domain_providers
 * The domain of the media listed in the media manager, given the edited
 * record ({ resModel, resId, ... }), to adapt them to the context the editor
 * is used in (see domain_helper.js). The first domain provided is used, the
 * media of the edited record by default.
 */

/**
 * Opens the media manager instead of the media dialog. The media manager relies
 * on backend views (SelectCreateDialog, kanban view), so this plugin is only
 * part of the backend assets: the editors of the frontend keep the MediaPlugin.
 */
export class MediaManagerPlugin extends MediaPlugin {
    /**
     * @param {Object} recordInfo the edited record ({ resModel, resId, ... })
     * @returns {Array} the domain of the media to list, see
     *      `media_manager_domain_providers`
     */
    getDomain(recordInfo) {
        for (const provider of this.getResource("media_manager_domain_providers")) {
            const domain = provider(recordInfo);
            if (domain) {
                return domain;
            }
        }
        return getRecordDomain(recordInfo.resModel, getBaseResId(recordInfo.resId));
    }

    /**
     * @override
     * Opens the media manager, or the old media dialog with
     * `params.useOldMediaDialog`.
     */
    openMediaDialog(params = {}, editableEl = null) {
        if (params.useOldMediaDialog) {
            return super.openMediaDialog(params, editableEl);
        }
        return this.openMediaManager(params, editableEl);
    }

    /**
     * Opens the media manager to insert or replace images.
     *
     * @param {Object} [params]
     * @param {HTMLElement} [params.node] the image to replace
     * @param {boolean} [params.multiSelect] whether several images can be
     *      chosen. By default, only when no image is replaced.
     * @param {Object} [params.searchDefaults] the filters of the search view
     *      active by default, e.g. `{ my_media_filter: 1 }` (as the
     *      `search_default_*` keys of a context)
     * @param {Function} [params.save] called with the chosen element (their
     *      list with `multiSelect`), the chosen attachments, `undefined` (the
     *      tab of the media dialog) and the replaced image, instead of
     *      inserting the chosen images.
     * @param {HTMLElement} [editableEl] the editable of the edited record
     */
    openMediaManager(params = {}, editableEl = null) {
        const recordInfo = this.getRecordInfo(editableEl);
        let mediaToReplace = params.node || null;
        const domain = this.getDomain(recordInfo);
        const multiSelect = params.multiSelect ?? !mediaToReplace;
        const dialogProps = getMediaManagerDialogProps(recordInfo);
        const searchDefaults = Object.entries(params.searchDefaults ?? {}).map(([name, value]) => [
            `search_default_${name}`,
            value,
        ]);
        return this.dependencies.dialog.addDialog(MediaManagerDialog, {
            ...dialogProps,
            context: { ...dialogProps.context, ...Object.fromEntries(searchDefaults) },
            domain,
            multiSelect,
            onSelected: async (resIds, records) => {
                if (!records.length) {
                    return;
                }
                const elements = [];
                for (const record of records) {
                    const imageEl = await loadImage(record.local_url);
                    imageEl.alt = record.display_name ?? "";
                    elements.push(imageEl);
                }
                if (params.save) {
                    // same arguments as the media dialog (without its tab)
                    const selection = multiSelect ? elements : elements[0];
                    await params.save(selection, records, undefined, mediaToReplace);
                    return;
                }
                // in sequence: each media is inserted after the previous one
                for (const el of elements) {
                    await this.onSaveMediaDialog(el, { node: mediaToReplace });
                    mediaToReplace = null;
                }
            },
        });
    }
}

const mediaPluginIndex = MAIN_PLUGINS.indexOf(MediaPlugin);
if (mediaPluginIndex !== -1) {
    MAIN_PLUGINS.splice(mediaPluginIndex, 1, MediaManagerPlugin);
}
