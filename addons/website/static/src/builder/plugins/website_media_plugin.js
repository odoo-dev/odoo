import { getBaseResId } from "@html_editor/backend/media_manager/media_manager_dialog";
import { MediaManagerPlugin } from "@html_editor/backend/media_manager/media_manager_plugin";
import { Plugin } from "@html_editor/plugin";
import { getWebsiteRecordDomain } from "@html_editor/main/media/media_manager/domain_helper";
import { registry } from "@web/core/registry";

/**
 * Lists the website media library in the media manager, with the media of the
 * edited record and the logo of the edited website.
 */
export class WebsiteMediaPlugin extends Plugin {
    static id = "websiteMedia";
    /** @type {import("plugins").WebsiteResources} */
    resources = {
        media_manager_domain_providers: ({ resModel, resId }) =>
            getWebsiteRecordDomain(
                resModel,
                getBaseResId(resId),
                this.services.website.currentWebsite?.id
            ),
    };
}

// The media manager replaces the media dialog, see `builderPluginsToRemove`.
registry.category("website-plugins").add(MediaManagerPlugin.name, MediaManagerPlugin);
registry.category("translation-plugins").add(MediaManagerPlugin.name, MediaManagerPlugin);
registry.category("website-plugins").add(WebsiteMediaPlugin.id, WebsiteMediaPlugin);
registry.category("translation-plugins").add(WebsiteMediaPlugin.id, WebsiteMediaPlugin);
