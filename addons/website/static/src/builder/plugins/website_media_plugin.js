import { getBaseResId } from "@html_editor/backend/media_manager/media_manager_dialog";
import { Plugin } from "@html_editor/plugin";
import { registry } from "@web/core/registry";
import { getWebsiteRecordDomain } from "./website_media_domain";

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

registry.category("website-plugins").add(WebsiteMediaPlugin.id, WebsiteMediaPlugin);
registry.category("translation-plugins").add(WebsiteMediaPlugin.id, WebsiteMediaPlugin);
