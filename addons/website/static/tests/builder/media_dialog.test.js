import { expect, test } from "@odoo/hoot";
import { dblclick, waitForNone } from "@odoo/hoot-dom";
import { contains } from "@web/../tests/web_test_helpers";
import {
    videoCard,
    waitForMediaManager,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";
import {
    defineWebsiteModels,
    setupWebsiteBuilder,
} from "@website/../tests/builder/website_helpers";

defineWebsiteModels();

test("Video size should be retained when the video or its options are changed", async () => {
    const videoUrl = "//www.youtube.com/embed/qxb74CMR748";
    await setupWebsiteBuilder(
        `<div class="media_iframe_video" data-oe-expression="${videoUrl}"
            style="width: 50% !important;"/>`
    );

    await dblclick(":iframe .media_iframe_video");
    await waitForMediaManager();
    await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
    await contains(
        ".modal .o_video_options_dialog [data-option='autoplay'] input[type='checkbox']"
    ).click();
    await contains(".modal .o_video_options_dialog .modal-footer .btn-primary").click();
    await waitForNone(".modal");
    expect(":iframe .media_iframe_video").toHaveAttribute("data-video-id", "dQw4w9WgXcQ");
    expect(":iframe .media_iframe_video").toHaveStyle(
        { width: "50% !important" },
        { inline: true }
    );
});
