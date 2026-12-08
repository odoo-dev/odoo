import { insertSnippet, registerWebsitePreviewTour } from "@website/js/tours/tour_utils";
import {
    closeMediaManager,
    selectImage,
    waitForMediaManager,
} from "@html_editor/../tests/tours/helpers/media_manager";

registerWebsitePreviewTour(
    "snippet_image",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({ id: "s_image", name: "Image" }, { ignoreLoading: true }),
        waitForMediaManager(),
        closeMediaManager(),
        {
            content: "Verify if the image placeholder has been removed",
            trigger: ":iframe footer:not(:has(.s_image > svg))",
        },
        ...insertSnippet({ id: "s_image", name: "Image" }, { ignoreLoading: true }),
        {
            content: "Verify that the image placeholder is within the page",
            trigger: ":iframe footer .s_image > svg",
        },
        selectImage("s_default_image.jpg"),
        {
            content:
                "Verify if the image has been added in the footer and if the image placeholder has been removed",
            trigger: ":iframe footer:not(:has(.s_image > svg)) img.o_we_custom_image",
        },
        {
            content: "Click on the 'undo' button",
            trigger: ".o_hb_snippets_top_actions button[data-icon='undo']",
            run: "click",
        },
        {
            content: "Check that the image and the image placeholder have been removed",
            trigger: ":iframe footer:not(:has(.s_image > svg)):not(:has(img.o_we_custom_image))",
        },
    ]
);
