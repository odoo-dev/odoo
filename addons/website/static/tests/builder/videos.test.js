import { describe, expect, mockFetch, test } from "@odoo/hoot";
import { dblclick, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { contains, MockServer } from "@web/../tests/web_test_helpers";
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

describe("edit the options of a video from the sidebar", () => {
    const EDIT_BUTTON = ".o_customize_tab [data-action-id='editVideo']";

    test("the new options are applied, the rest of the video is kept", async () => {
        await setupWebsiteBuilder(`
            <div>
                <div class="media_iframe_video rounded mx-auto" style="width: 50%;"
                     data-platform="youtube" data-video-id="dQw4w9WgXcQ"
                     data-base-url="${YOUTUBE_URL}" data-is-vertical="true"
                     data-embed-url="https://www.youtube.com/embed/dQw4w9WgXcQ?rel=0&autoplay=0"
                     data-video-description="My own description">
                    <div class="css_editable_mode_display"></div>
                    <div class="media_iframe_video_size_for_vertical"></div>
                    <iframe frameborder="0" allowfullscreen="allowfullscreen"></iframe>
                </div>
            </div>
        `);
        await contains(":iframe .media_iframe_video").click();
        expect(EDIT_BUTTON).toHaveText("Edit");
        expect(
            ".o_customize_tab [data-action-id='replaceMedia'] ~ [data-action-id='editVideo']"
        ).toHaveCount(1);
        await contains(EDIT_BUTTON).click();
        // no media to choose: the options of the video are displayed
        await waitFor(OPTIONS_DIALOG);
        expect(".modal .media-manager-kanban-view").toHaveCount(0);
        await contains(`${OPTIONS_DIALOG} [data-option='loop'] input[type=checkbox]`).click();
        await contains(`${OPTIONS_DIALOG} [data-option='isVertical'] input[type=checkbox]`).click();
        await contains(`${OPTIONS_DIALOG} .modal-footer .btn-primary:contains(Save)`).click();
        await waitForNone(".modal");

        const video = ":iframe .media_iframe_video";
        expect(video).toHaveCount(1);
        expect(video).toHaveAttribute("data-embed-url", /loop=1/);
        expect(video).not.toHaveAttribute("data-is-vertical");
        expect(video).toHaveClass("rounded mx-auto");
        expect(video).toHaveAttribute("style", "width: 50%;");
        expect(video).toHaveAttribute("data-video-description", "My own description");
        // its options are still displayed
        expect(EDIT_BUTTON).toHaveCount(1);
    });

    test("discarding the dialog changes nothing", async () => {
        await setupWebsiteBuilder(videoContent);
        const videoEl = queryOne(":iframe .media_iframe_video");
        await contains(":iframe .media_iframe_video").click();
        await contains(EDIT_BUTTON).click();
        await contains(`${OPTIONS_DIALOG} .modal-footer .btn-secondary`).click();
        await waitForNone(".modal");
        expect(queryOne(":iframe .media_iframe_video")).toBe(videoEl);
    });

    test("only the videos can be edited", async () => {
        await setupWebsiteBuilder(
            `<div><img class="a_nice_img" src="/web/static/img/logo.png"></div>`
        );
        await contains(":iframe img.a_nice_img").click();
        await waitFor(".o_customize_tab [data-action-id='replaceMedia']");
        expect(EDIT_BUTTON).toHaveCount(0);
    });
});

const VIDEO_FILE_SRC = "https://example.com/video/my-video.mp4";
const VIDEO_FILE_CARD = `${CARD}:has(.o_image[title='my-video.mp4'])`;

/** A video file of the website media library (the website builder allows them). */
function createVideoFileAttachment() {
    MockServer.env["ir.attachment"].create({
        name: "my-video.mp4",
        mimetype: "video/mp4",
        type: "url",
        url: VIDEO_FILE_SRC,
        local_url: VIDEO_FILE_SRC,
        public: true,
    });
}

test("insert a video file from the media manager", async () => {
    await setupWebsiteBuilder(`
        <div>
            <div class="media_iframe_video o_snippet_drop_in_only">
                <div class="css_editable_mode_display"></div>
                <div class="media_iframe_video_size"></div>
                <iframe frameborder="0" allowfullscreen="allowfullscreen" aria-label="Video"></iframe>
            </div>
        </div>
    `);
    createVideoFileAttachment();
    await dblclick(":iframe iframe");
    await waitForMediaManager();
    await contains(`${VIDEO_FILE_CARD} .o_kanban_image`).click();
    await waitFor(`${OPTIONS_DIALOG} .o_video_options_preview video`);
    // the fullscreen button of a native player cannot be hidden
    expect(`${OPTIONS_DIALOG} [data-option='hideFullscreen']`).toHaveCount(0);
    await contains(`${OPTIONS_DIALOG} [data-option='loop'] input[type=checkbox]`).click();
    await contains(`${OPTIONS_DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
    await waitForNone(".modal");

    const videoEl = await waitFor(":iframe .media_iframe_video video");
    expect(":iframe .media_iframe_video iframe").toHaveCount(0);
    expect(videoEl).toHaveAttribute("src", VIDEO_FILE_SRC);
    expect(videoEl).toHaveAttribute("loop");
    expect(queryOne(":iframe .media_iframe_video").dataset.platform).toBe("video_file");
});

test("a video file is replaced by another video", async () => {
    await setupWebsiteBuilder(`
        <div>
            <div class="media_iframe_video o_snippet_drop_in_only" data-platform="video_file">
                <div class="css_editable_mode_display"></div>
                <div class="media_iframe_video_size"></div>
                <video src="${VIDEO_FILE_SRC}" playsinline="" contenteditable="false" loop=""></video>
            </div>
        </div>
    `);
    createVideoFileAttachment();
    await dblclick(":iframe video");
    await waitForMediaManager();
    // the videos of the platforms and the video files, no image
    expect(VIDEO_FILE_CARD).toHaveCount(1);
    expect(VIDEO_CARD).toHaveCount(3);
    expect(CARD).toHaveCount(4);
});
