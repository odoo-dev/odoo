import {
    insertSnippet,
    registerWebsitePreviewTour,
    changeImageShape,
} from "@website/js/tours/tour_utils";
import {
    selectImage,
    waitForMediaManager,
} from "@html_editor/../tests/tours/helpers/media_manager";

/**
 * The purpose of this tour is to check the media replacement flow.
 */
registerWebsitePreviewTour(
    "test_replace_media",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            name: "Title - Image",
            id: "s_picture",
            groupName: "Images",
        }),
        {
            content: "select image",
            trigger: ":iframe .s_picture figure img",
            run: "click",
        },
        {
            content: "ensure image size is displayed",
            trigger:
                ".o_customize_tab [data-container-title='Image'] .o_hb_options_container_header:contains('kb')",
        },
        ...changeImageShape(),
        {
            content: "Open MediaDialog from an image",
            trigger: "button[data-action-id='replaceMedia']",
            run: "click",
        },
        waitForMediaManager(),
        selectImage("sample.svg"),
        {
            content: "ensure the svg does have a shape",
            trigger: ":iframe .s_picture figure img[data-shape]",
        },
        {
            content: "ensure image size is displayed",
            trigger: ".o_customize_tab [data-container-title='Image'] span[title='Size']",
        },
        {
            trigger: ".o_hb_image_size_info[title=Size]:contains(0.6 kB)",
        },
    ]
);
