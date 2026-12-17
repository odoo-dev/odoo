import {
    clickOnSave,
    insertSnippet,
    registerWebsitePreviewTour,
    changeImageShape,
    openPowerbox,
} from "@website/js/tours/tour_utils";
import {
    closeMediaManager,
    confirmMediaManager,
    documentCard,
    imageCard,
    importImageLink,
    MEDIA_MANAGER,
    selectDocument,
    selectImage,
    waitForMediaManager,
} from "@html_editor/../tests/tours/helpers/media_manager";

registerWebsitePreviewTour(
    "website_media_dialog_undraw",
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
            content: "Open the media manager from the snippet",
            trigger: ":iframe .s_text_image img",
            run: "dblclick",
        },
        waitForMediaManager(),
        {
            content: "Search for 'banner' to call the media library", // Mocked call
            trigger: `${MEDIA_MANAGER} .o_searchview_input`,
            run: "edit banner",
        },
        {
            content: "Validate the search",
            trigger: ".o_searchview_autocomplete .o-dropdown-item.focus",
            run: "click",
        },
        {
            content: "Check that the media library result is listed",
            trigger: `${MEDIA_MANAGER} .o_media_manager_external_card[data-source=media_library] img`,
        },
        closeMediaManager(),
    ]
);

registerWebsitePreviewTour(
    "website_media_dialog_external_library",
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
            content: "Open the media dialog from the snippet",
            trigger: ":iframe .s_text_image img",
            run: "dblclick",
        },
        {
            content: "Dummy search to call the media library",
            trigger: ".o_select_media_dialog .o_we_search",
            run: "edit a",
        },
        {
            content: "Choose the media library to only show its media",
            trigger: ".o_select_media_dialog .o_we_search_select",
            run: "select Illustrations",
        },
        {
            content: "Double click on the first image",
            trigger: ".o_select_media_dialog img.o_we_attachment_highlight",
            run: "click",
        },
        {
            content: "Reopen the media dialog",
            trigger: ":iframe .s_text_image img",
            run: "dblclick",
        },
        {
            content: "Check that the image was created only once",
            trigger:
                ".o_select_media_dialog .o_we_existing_attachments .o_existing_attachment_cell img[src^='/html_editor/shape/illustration/']",
            run() {
                const listEl = this.anchor.closest(
                    ".o_select_media_dialog .o_we_existing_attachments"
                );
                const selector =
                    ".o_existing_attachment_cell img[src^='/html_editor/shape/illustration/']";
                const uploadedImgs = listEl.querySelectorAll(
                    `${selector}[title='${this.anchor.title}']`
                );
                if (uploadedImgs.length !== 1) {
                    throw new Error(
                        `${uploadedImgs.length} attachment(s) were found. Exactly 1 should have been created.`
                    );
                }
            },
        },
        {
            content: "Click on the first illustration image",
            trigger: ".o_select_media_dialog .o_we_attachment_highlight",
            run: "click",
        },
        {
            content: "Select the image",
            trigger: ":iframe .s_text_image img",
            run: "click",
        },
        {
            content: "Try to crop the image",
            trigger: "#oe_snippets .o_we_customize_panel .o_we_user_value_widget[data-crop='true']",
            run: "click",
        },
        {
            content: "Observe the crop is denied for illustration image",
            trigger: ".o_notification_manager .o_notification",
        },
        ...clickOnSave(),
    ]
);

registerWebsitePreviewTour(
    "website_media_dialog_icons",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            id: "s_social_media",
            name: "Social Media",
        }),
        {
            content: "Open MediaDialog from a snippet icon",
            trigger: ":iframe .s_social_media [data-icon='oi_instagram']",
            run: "dblclick",
        },
        {
            content: "Check that every listed icon renders correctly",
            trigger: ".o_select_media_dialog .font-icons-icons .font-icons-icon",
            async run() {
                await document.fonts.ready;
                const ICON_WIDTH = 21;
                const failures = [
                    ...this.anchor
                        .closest(".font-icons-icons")
                        .querySelectorAll(".font-icons-icon"),
                ]
                    .filter(
                        (iconEl) =>
                            parseInt(getComputedStyle(iconEl, "::before").width) !== ICON_WIDTH
                    )
                    .map((iconEl) => iconEl.dataset.icon);

                if (failures.length) {
                    throw new Error(`Icons not correctly rendered: ${failures.join(", ")}`);
                }
            },
        },
        {
            content: "Pick the same icon",
            trigger: ".o_select_media_dialog .o_we_attachment_selected[data-icon='oi_instagram']",
            run: "click",
        },
        {
            content: "Check if the icon remains the same",
            trigger: ":iframe .s_social_media [data-icon='oi_instagram']",
        },
        {
            content: "Open MediaDialog again",
            trigger: ":iframe .s_social_media [data-icon='oi_instagram']",
            run: "dblclick",
        },
        {
            content: "Click on the ADD button",
            trigger: ".o_select_media_dialog .btn:contains(Add)",
            run: "click",
        },
        {
            content: "Check if the icon remains the same",
            trigger: ":iframe .s_social_media [data-icon='oi_instagram']",
        },
        ...clickOnSave(),
    ]
);

// Disabled in test_ui.py, see task-6089891.
registerWebsitePreviewTour(
    "website_media_dialog_image_shape",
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
            content: "Click on the image",
            trigger: ":iframe .s_text_image img:not(:visible), :iframe .s_text_image img",
            run: "click",
        },
        ...changeImageShape(),
        {
            content: "Open MediaDialog from an image",
            trigger: ".btn-success[data-action-id='replaceMedia']",
            run: "click",
        },
        {
            content: "Click on the 'Icons' tab",
            trigger:
                '.o_select_media_dialog .o_notebook_headers .nav-item button:contains("Icons")',
            run: "click",
        },
        {
            content: "Select an icon",
            trigger:
                ".o_select_media_dialog:has(.nav-link.active:contains('Icons')) .tab-content span[data-icon='favorite']",
            run: "click",
        },
        {
            content: "Checks that the icon doesn't have a shape",
            trigger: ":iframe .s_text_image [data-icon='favorite']:not([data-shape])",
        },
    ]
);

// Disabled in test_ui.py, see task-6089891.
registerWebsitePreviewTour(
    "website_media_dialog_insert_icon",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            id: "s_text_block",
            name: "Text",
            groupName: "Text",
        }),
        {
            content: "Click on the first paragraph",
            trigger: ":iframe .s_text_block p",
            run: "editor test",
        },
        openPowerbox(":iframe .s_text_block p:last-child"),
        {
            content: "Click on the media item from powerbox",
            trigger: "div.o-we-command-name:contains('Media')",
            run: "click",
        },
        {
            content: "Click on the 'Icons' tab",
            trigger: ".o_select_media_dialog button.nav-link:contains('Icons')",
            run: "click",
        },
        {
            content: "Click on the first icon",
            trigger: ".o_select_media_dialog .font-icons-icon",
            run: "click",
        },
        {
            content: "Verify that the icon was inserted",
            trigger: ":iframe .s_text_block p > span.oi",
        },
    ]
);

registerWebsitePreviewTour(
    "website_media_dialog_insert_file",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            id: "s_text_block",
            name: "Text",
            groupName: "Text",
        }),
        {
            content: "Click on the first paragraph",
            trigger: ":iframe .s_text_block p",
            run: "editor test",
        },
        openPowerbox(":iframe .s_text_block p:last-child"),
        {
            content: "Click on the media item from powerbox",
            trigger: "div.o-we-command-name:contains('Media')",
            run: "click",
        },
        selectDocument("doc.txt"),
        confirmMediaManager(),
        {
            content: "Verify that the document was inserted and replace it with a double click",
            trigger: ":iframe .s_text_block p > .o_file_box:contains(doc.txt)",
            run: "dblclick",
        },
        {
            content: "Only the documents are listed",
            trigger: `${documentCard("other.txt")}:not(:has(.o_kanban_image img))`,
        },
        selectDocument("other.txt"),
        {
            content: "Verify that the document was replaced",
            trigger:
                ":iframe .s_text_block p:not(:contains(doc.txt)) > .o_file_box:contains(other.txt)",
        },
    ]
);

registerWebsitePreviewTour(
    "website_media_dialog_insert_media",
    {
        edition: true,
    },
    () => [
        ...insertSnippet({
            id: "s_text_block",
            name: "Text",
            groupName: "Text",
        }),
        {
            content: "Click on the first paragraph",
            trigger: ":iframe .s_text_block p",
            run: "editor test",
        },
        openPowerbox(":iframe .s_text_block p:last-child"),
        {
            content: "Click on the media item from powerbox",
            trigger: "div.o-we-command-name:contains('Media')",
            run: "click",
        },
        selectImage("landscape_md_1.jpg"),
        confirmMediaManager(),
        {
            content: "Verify that the image was inserted",
            trigger: ":iframe .s_text_block p img[alt='landscape_md_1.jpg']",
        },
    ]
);

registerWebsitePreviewTour(
    "website_replace_remove_image",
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
            content: "Open the media dialog from the snippet",
            trigger: ":iframe .s_text_image img",
            run: "dblclick",
        },
        ...importImageLink("/website/static/src/img/backgrounds/city.jpg"),
        selectImage("city.jpg"),
        {
            content: "Open the media dialog from the snippet",
            trigger: ":iframe .s_text_image img[alt='city.jpg']",
            run: "dblclick",
        },
        {
            content: "Open the menu of the attachment",
            trigger: `${imageCard("city.jpg")} .o_dropdown_kanban button`,
            run: "click",
        },
        {
            content: "Remove the attachment",
            trigger: ".o-dropdown--kanban-record-menu .dropdown-item:contains(Delete)",
            run: "click",
        },
        {
            content: "Confirm the removal of the attachment",
            trigger: ".modal:not(.o_inactive_modal) .modal-footer .btn:contains(Delete)",
            run: "click",
        },
        {
            content: "Wait for the attachment to be removed",
            trigger: `${MEDIA_MANAGER} .o_kanban_renderer:not(:has(img[alt='city.jpg']))`,
        },
        closeMediaManager(),
        ...clickOnSave(),
        {
            content: "Ensure the image is replaced with a placeholder thumbnail",
            trigger:
                ":iframe .s_text_image img[src='/html_editor/static/src/img/placeholder_thumbnail.png']",
        },
    ]
);
