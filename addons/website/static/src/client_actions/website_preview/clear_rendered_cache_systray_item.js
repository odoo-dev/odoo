import { useService } from "@web/core/utils/hooks";
import { Component, proxy, useProps } from "@odoo/owl";

export class ClearRenderedCacheSystrayItem extends Component {
    static template = "website.ClearRenderedCacheSystrayItem";
    props = useProps({});

    setup() {
        this.website = useService("website");
        this.orm = useService("orm");
        this.state = proxy({ processing: false });
    }

    async clearRenderedCache() {
        if (this.state.processing) {
            return;
        }
        this.state.processing = true;
        try {
            await this.orm.call("website", "action_clear_rendered_cache", []);
            this.website.contentWindow?.location.reload();
        } finally {
            this.state.processing = false;
        }
    }
}
