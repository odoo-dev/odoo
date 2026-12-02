import {
    clickOnSave,
    clickOnSnippet,
    insertSnippet,
    registerWebsitePreviewTour,
    goBackToBlocks,
} from "@website/js/tours/tour_utils";
import { selectImage } from "@html_editor/../tests/tours/helpers/media_manager";

const snippet = {
    id: "s_text_image",
    name: "Text - Image",
    groupName: "Content",
};

registerWebsitePreviewTour(
    "website_replace_grid_image",
    {
        edition: true,
    },
    () => [
        ...insertSnippet(snippet),
        {
            // TODO: should check if o_loading_screen is not present (TO check with PIPU)
            // Await commit in the history
            trigger: `:iframe:has(#wrap[contenteditable='true'])`,
        },
        ...clickOnSnippet(snippet),
        {
            content: "Toggle to grid mode",
            trigger: "[data-action-id='setGridLayout']",
            run: "click",
        },
        {
            content: "Replace image",
            trigger: ":iframe .s_text_image img",
            run: "dblclick",
        },
        selectImage("landscape_md_1.jpg"),
        goBackToBlocks(),
        {
            content: "Add new image to grid",
            trigger:
                ".o_block_tab:not(.o_we_ongoing_insertion) #snippet_content .o_snippet[name='Image'].o_draggable .o_snippet_thumbnail",
            run: "drag_and_drop :iframe .s_text_image .row.o_grid_mode",
        },
        selectImage("s_banner_default_image2.webp"),
        {
            content: "Replace new image",
            trigger:
                ':iframe .s_text_image .o_grid_item_image img[src*="s_banner_default_image2.webp"]',
            run: "dblclick",
        },
        selectImage("landscape_md_1.jpg"),
        ...clickOnSave(),
    ]
);
