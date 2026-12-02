import { insertSnippet, registerWebsitePreviewTour } from "@website/js/tours/tour_utils";
import {
    confirmVideoOptions,
    MEDIA_MANAGER,
    selectVideo,
    waitForMediaManager,
} from "@html_editor/../tests/tours/helpers/media_manager";

const videoUrl = "https://youtu.be/nbso3NVz3p8";

registerWebsitePreviewTour(
    "website_media_iframe_video",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            id: "s_text_image",
            name: "Text - Image",
            groupName: "Content",
        }),
        {
            content: "Drop the video snippet in the text - image snippet",
            trigger:
                ".o_block_tab:not(.o_we_ongoing_insertion) #snippet_content .o_snippet[name='Video'].o_draggable .o_snippet_thumbnail",
            run: "drag_and_drop :iframe .s_text_image .oe_drop_zone:last",
        },
        waitForMediaManager(),
        {
            content: "Display the url input",
            trigger: `${MEDIA_MANAGER} .btn-import-video-url`,
            run: "click",
        },
        {
            content: "Enter the video link",
            trigger: `${MEDIA_MANAGER} input.o_we_url_input`,
            run: `edit ${videoUrl}`,
        },
        {
            content: "Wait for the video link to be validated",
            trigger: `${MEDIA_MANAGER} .o_we_url_success`,
        },
        {
            content: "Remove the video link",
            trigger: `${MEDIA_MANAGER} input.o_we_url_input`,
            run: "clear",
        },
        {
            content: "The empty url input should not be in valid state",
            trigger: `${MEDIA_MANAGER} .input-group:has(input.o_we_url_input):not(:has(.o_we_url_success))`,
        },
        {
            content: "Enter the video link",
            trigger: `${MEDIA_MANAGER} input.o_we_url_input`,
            run: `edit ${videoUrl}`,
        },
        {
            content: "Wait for the video link to be validated",
            trigger: `${MEDIA_MANAGER} .o_we_url_success`,
        },
        {
            content: "Import the video link",
            trigger: `${MEDIA_MANAGER} .btn-import-video-url`,
            run: "click",
        },
        selectVideo("YouTube - nbso3NVz3p8"),
        {
            content: "Check that the video is previewed",
            trigger: ".o_video_options_dialog .o_video_options_preview iframe[src*='nbso3NVz3p8']",
        },
        confirmVideoOptions(),
        {
            content: "Check that the video is inserted",
            trigger: ":iframe .s_text_image .media_iframe_video[data-embed-url*='nbso3NVz3p8']",
        },
    ]
);
