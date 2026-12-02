import { describe, expect, test } from "@odoo/hoot";
import { CORE_PLUGINS, MAIN_PLUGINS } from "@html_builder/core/core_plugins";
import { MediaManagerPlugin } from "@html_editor/backend/media_manager/media_manager_plugin";
import { MediaPlugin } from "@html_editor/main/media/media_plugin";

describe.current.tags("headless");

test("the builders use the media manager, whatever the load order of the modules", () => {
    for (const plugins of [MAIN_PLUGINS, CORE_PLUGINS]) {
        expect(plugins.filter((P) => P === MediaManagerPlugin)).toHaveLength(1);
        expect(plugins).not.toInclude(MediaPlugin);
    }
});
