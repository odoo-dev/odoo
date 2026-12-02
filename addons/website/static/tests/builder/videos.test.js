import { expect, mockFetch, test } from "@odoo/hoot";
import { dblclick, waitFor, waitForNone } from "@odoo/hoot-dom";
import { contains } from "@web/../tests/web_test_helpers";
import {
    CARD,
    VIDEO_CARD,
    videoCard,
    waitForMediaManager,
    YOUTUBE_URL,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";
import { defineWebsiteModels, setupWebsiteBuilder } from "./website_helpers";

defineWebsiteModels();

const OPTIONS_DIALOG = ".modal .o_video_options_dialog";

const videoContent = `
    <div>
        <div data-oe-expression="//www.youtube.com/embed/wf9gPmNc2sc?rel=0&autoplay=0"
             class="media_iframe_video o_snippet_drop_in_only">
            <div class="css_editable_mode_display"></div>
            <div class="media_iframe_video_size"></div>
            <iframe frameborder="0" allowfullscreen="allowfullscreen" aria-label="Video"></iframe>
        </div>
    </div>
`;

test("double click on video", async () => {
    await setupWebsiteBuilder(`
        <div>
            <div class="media_iframe_video o_snippet_drop_in_only">
                <div class="css_editable_mode_display"></div>
                <div class="media_iframe_video_size"></div>
                <iframe frameborder="0" allowfullscreen="allowfullscreen" aria-label="Video"></iframe>
            </div>
        </div>
    `);
    expect(".modal-content").toHaveCount(0);
    await dblclick(":iframe iframe");
    await waitForMediaManager();
    // a video is replaced by another video
    expect(VIDEO_CARD).toHaveCount(3);
    expect(CARD).toHaveCount(3);
    expect(".modal .btn-import-video-url").toHaveCount(1);
});

test("vertical toggle of video options", async () => {
    await setupWebsiteBuilder(videoContent);

    expect(".modal-content").toHaveCount(0);
    await dblclick(":iframe iframe");
    await waitForMediaManager();
    await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
    await waitFor(`${OPTIONS_DIALOG} .o_video_options_preview .media_iframe_video_size`);
    // Toggle the “Vertical” option
    await contains(`${OPTIONS_DIALOG} [data-option='isVertical'] input[type=checkbox]`).click();

    // Confirm vertical class is applied in the preview area
    await waitFor(
        `${OPTIONS_DIALOG} .o_video_options_preview .media_iframe_video_size_for_vertical`
    );
    await contains(`${OPTIONS_DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
    await waitForNone(".modal");
    // Verify the vertical class persists in the website preview
    expect(":iframe .media_iframe_video .media_iframe_video_size_for_vertical").toHaveCount(1);
});

test("Description option sets the video description", async () => {
    await setupWebsiteBuilder(videoContent);
    await contains(":iframe .media_iframe_video").click();
    expect(".o_customize_tab [data-label='Description'] input").toHaveCount(1);
    expect(":iframe .media_iframe_video").not.toHaveAttribute("data-video-description");
    await contains(".o_customize_tab [data-label='Description'] input").edit(
        "My video description"
    );
    expect(":iframe .media_iframe_video").toHaveAttribute(
        "data-video-description",
        "My video description"
    );
});

for (const action of ["adding", "replacing"]) {
    test(`${action} a video uses its title as the description`, async () => {
        await setupWebsiteBuilder(
            action === "replacing"
                ? videoContent.replace(
                      'class="media_iframe_video',
                      'data-video-description="Previous video description" class="media_iframe_video'
                  )
                : '<div><div class="media_iframe_video"><iframe></iframe></div></div>'
        );
        await dblclick(":iframe iframe");
        await waitForMediaManager();
        await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
        // the title of the video (oEmbed)
        mockFetch(() => JSON.stringify({ title: "My video title" }));
        await contains(`${OPTIONS_DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
        await waitForNone(".modal");

        expect(":iframe .media_iframe_video").toHaveAttribute(
            "data-video-description",
            "My video title"
        );
    });
}

test("choosing the same video again keeps its description", async () => {
    await setupWebsiteBuilder(`
        <div>
            <div class="media_iframe_video o_snippet_drop_in_only" data-platform="youtube"
                 data-video-id="dQw4w9WgXcQ" data-base-url="${YOUTUBE_URL}"
                 data-embed-url="https://www.youtube.com/embed/dQw4w9WgXcQ?rel=0&autoplay=0"
                 data-video-description="My own description">
                <div class="css_editable_mode_display"></div>
                <div class="media_iframe_video_size"></div>
                <iframe frameborder="0" allowfullscreen="allowfullscreen"></iframe>
            </div>
        </div>
    `);
    await dblclick(":iframe iframe");
    await waitForMediaManager();
    await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
    // the title of the video (oEmbed)
    mockFetch(() => JSON.stringify({ title: "My video title" }));
    // only the options of the video change
    await contains(`${OPTIONS_DIALOG} [data-option='loop'] input[type=checkbox]`).click();
    await contains(`${OPTIONS_DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
    await waitForNone(".modal");

    expect(":iframe .media_iframe_video").toHaveAttribute("data-embed-url", /loop=1/);
    expect(":iframe .media_iframe_video").toHaveAttribute(
        "data-video-description",
        "My own description"
    );
});
