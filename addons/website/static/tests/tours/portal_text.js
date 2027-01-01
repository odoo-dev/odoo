import {
    clickOnEditAndWaitEditMode,
    clickOnSave,
    goBackToBlocks,
    registerWebsitePreviewTour,
} from "@website/js/tours/tour_utils";

const text = ":iframe .o_portal_cards > .o_portal_text";
const sideText = ":iframe .o_portal_side_texts > .o_portal_text";

const dropText = (dropzone) => ({
    content: "Drop a text",
    trigger: "#snippet_content .o_snippet[name='Text'].o_draggable .o_snippet_thumbnail",
    run: `drag_and_drop :iframe ${dropzone}`,
});
const write = (selector, content) => ({
    content: `Write "${content}"`,
    trigger: `${selector} p`,
    run: `editor ${content}`,
});

registerWebsitePreviewTour("portal_text", { edition: true }, () => [
    {
        content: "Wait for the builder to be open, as it moves the portal sidebar",
        trigger: ".o_builder_sidebar_open",
        async run() {
            await Promise.all(this.anchor.getAnimations().map(({ finished }) => finished));
        },
    },
    dropText(".o_portal_side_texts:last > .oe_drop_zone"),
    write(sideText, "Hours"),
    goBackToBlocks(),
    dropText(".o_portal_cards > .oe_drop_zone:first"),
    write(text, "Documents"),
    ...clickOnSave(),
    {
        content: "The texts are saved, the first one before the cards",
        trigger: `:iframe body:has(.o_portal_side_texts:contains(Hours)) .o_portal_text:contains(Documents) + .o_portal_index_card`,
    },
    ...clickOnEditAndWaitEditMode(),
    write(sideText, "Opening hours"),
    {
        content: "Select the first text",
        trigger: `${text} p`,
        run: "click",
    },
    {
        content: "Remove it",
        trigger: ".o_overlay_options .oe_snippet_remove",
        run: "click",
    },
    ...clickOnSave(),
]);
