import {
    insertSnippet,
    registerWebsitePreviewTour,
    unfoldOptionsGroup,
} from "@website/js/tours/tour_utils";

import { FileSelectorControlPanel } from "@html_editor/main/media/media_dialog/file_selector";
import { patch } from "@web/core/utils/patch";
import {
    MEDIA_MANAGER,
    selectImage,
    waitForMediaManager,
} from "@html_editor/../tests/tours/helpers/media_manager";

/**
 * The images uploaded by the tours: the icon has a format that is not supported.
 */
function getTestFiles() {
    const getFileFromB64 = (fileData) => {
        const binary = atob(fileData[2]);
        let len = binary.length;
        const arr = new Uint8Array(len);
        while (len--) {
            arr[len] = binary.charCodeAt(len);
        }
        return new File([arr], fileData[1], { type: fileData[0] });
    };

    return [
        getFileFromB64([
            "image/vnd.microsoft.icon",
            "icon.ico",
            "AAABAAEAAQEAAAEAIAAwAAAAFgAAACgAAAABAAAAAgAAAAEAIAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAAAA==",
        ]),
        getFileFromB64([
            "image/webp",
            "image.webp",
            "UklGRhwAAABXRUJQVlA4TBAAAAAvE8AEAAfQhuh//wMR0f8A",
        ]),
        getFileFromB64([
            "image/png",
            "image.png",
            "iVBORw0KGgoAAAANSUhEUgAAAGQAAABkCAYAAABw4pVUAAAApElEQVR42u3RAQ0AAAjDMO5fNCCDkC5z0HTVrisFCBABASIgQAQEiIAAAQJEQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAREQIAICBABASIgQAQECBAgAgJEQIAIyPcGFY7HnV2aPXoAAAAASUVORK5CYII=",
        ]),
        getFileFromB64([
            "image/jpeg",
            "image.jpeg",
            "/9j/4AAQSkZJRgABAQAAAQABAAD//gAfQ29tcHJlc3NlZCBieSBqcGVnLXJlY29tcHJlc3P/2wCEAA0NDQ0ODQ4QEA4UFhMWFB4bGRkbHi0gIiAiIC1EKjIqKjIqRDxJOzc7STxsVUtLVWx9aWNpfZeHh5e+tb75+f8BDQ0NDQ4NDhAQDhQWExYUHhsZGRseLSAiICIgLUQqMioqMipEPEk7NztJPGxVS0tVbH1pY2l9l4eHl761vvn5///CABEIAEsASwMBIgACEQEDEQH/xAAVAAEBAAAAAAAAAAAAAAAAAAAABv/aAAgBAQAAAACHAAAAAAAAAAAAAAAAH//EABUBAQEAAAAAAAAAAAAAAAAAAAAH/9oACAECEAAAAKYAAAB//8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/2gAIAQMQAAAAngAAAf/EABQQAQAAAAAAAAAAAAAAAAAAAGD/2gAIAQEAAT8ASf/EABQRAQAAAAAAAAAAAAAAAAAAAED/2gAIAQIBAT8AT//EABQRAQAAAAAAAAAAAAAAAAAAAED/2gAIAQMBAT8AT//Z",
        ]),
    ];
}

const patchMediaDialog = () =>
    patch(FileSelectorControlPanel.prototype, {
        async onChangeFileInput() {
            let files = getTestFiles();
            if (!this.props.multiSelect) {
                files = [files[2]];
            }
            await this.props.uploadFiles(files);
        },
    });

let unpatchMediaDialog = null;

const insertSnippetsSteps = () => [
    ...insertSnippet({
        id: "s_text_image",
        name: "Text - Image",
        groupName: "Content",
    }),
    ...insertSnippet({
        id: "s_image_gallery",
        name: "Image Gallery",
        groupName: "Images",
    }),
];

const setupSteps = function () {
    return [
        {
            content: "reload to load patch",
            trigger: ".o_website_preview",
            run() {
                unpatchMediaDialog = patchMediaDialog();
            },
        },
        ...insertSnippetsSteps(),
    ];
};

/**
 * Upload files from the media manager, as a test cannot select local files.
 *
 * @param {(files: File[]) => File[]} [filterFiles] the files to upload, among
 *      the test files
 */
function uploadFiles(filterFiles = (files) => files) {
    return {
        content: "Upload the files",
        trigger: `${MEDIA_MANAGER} .media-manager-side-panel-buttons button:contains(Upload)`,
        async run({ inputFiles }) {
            await inputFiles(`${MEDIA_MANAGER} .o_file_input`, filterFiles(getTestFiles()));
        },
    };
}

const formatErrorMsg =
    "format is not supported. Try with: .gif, .jpe, .jpeg, .jpg, .png, .svg, .webp";

registerWebsitePreviewTour(
    "test_image_upload_progress",
    {
        edition: true,
    },
    () => [
        ...insertSnippetsSteps(),
        // 1. Check multi image upload
        {
            content: "click on dropped snippet",
            trigger: ":iframe #wrap .s_image_gallery .img",
            run: "click",
        },
        ...unfoldOptionsGroup("Image Gallery"),
        {
            content: "click on add images to open the media manager (in multi mode)",
            trigger: "button[data-action-id='addImage']:not([data-action-param])",
            run: "click",
        },
        waitForMediaManager(),
        uploadFiles(),
        {
            content: "check upload progress bar is correctly shown (1)",
            trigger: `.o_we_progressbar:contains('icon.ico'):contains('${formatErrorMsg}')`,
        },
        {
            content: "check upload progress bar is correctly shown (2)",
            trigger: ".o_we_progressbar:contains('image.webp') .o_notification_indicator_success",
        },
        {
            content: "check upload progress bar is correctly shown (3)",
            trigger: ".o_we_progressbar:contains('image.png') .o_notification_indicator_success",
        },
        {
            content: "check upload progress bar is correctly shown (4)",
            trigger: ".o_we_progressbar:contains('image.jpeg') .o_notification_indicator_success",
        },
        {
            trigger: ".o_notification",
        },
        {
            content: "there should only have one notification toaster",
            trigger: ".o_notification:count(1)",
        },
        {
            content: "close the media manager",
            trigger: `${MEDIA_MANAGER} .o_form_button_cancel`,
            run: "click",
        },
        {
            content: "toaster should disappear after a few seconds",
            trigger: "body:not(:has(.o_we_progressbar))",
        },
        // 2. Check success single image upload
        {
            content: "click on dropped snippet",
            trigger: ":iframe #wrap .s_text_image .img",
            run: "click",
        },
        {
            content: "click on replace media to open the media manager",
            trigger: "button[data-action-id='replaceMedia']",
            run: "click",
        },
        waitForMediaManager(),
        // (renamed: the same image is not uploaded twice)
        uploadFiles((files) =>
            files
                .filter((file) => file.name === "image.png")
                .map((file) => new File([file], "replacement.png", { type: file.type }))
        ),
        {
            content: "check upload progress bar is correctly shown",
            trigger: ".o_we_progressbar:contains('replacement.png')",
        },
        {
            content: "there should only have one notification toaster",
            trigger: ".o_notification:count(1)",
        },
        {
            content: "the upload progress toast was updated",
            trigger:
                ".o_we_progressbar:contains('replacement.png') .o_notification_indicator_success",
        },
        selectImage("replacement.png"),
        {
            content: "the uploaded image replaced the image",
            trigger: ":iframe #wrap img[alt='replacement.png']",
        },
        {
            content:
                "toaster should disappear after a few seconds if the uploaded image is successful",
            trigger: "body:not(:has(.o_we_progressbar))",
        },
        // 3. Check error single image upload
        {
            content: "click on dropped snippet",
            trigger: ":iframe #wrap .s_text_image .img",
            run: "click",
        },
        {
            content: "click on replace media to open the media manager",
            trigger: "button[data-action-id='replaceMedia']",
            run: "click",
        },
        waitForMediaManager(),
        uploadFiles((files) => files.filter((file) => file.name === "icon.ico")),
        {
            content: "check upload progress bar is correctly shown",
            trigger: `.o_we_progressbar:contains('icon.ico'):contains('${formatErrorMsg}')`,
        },
        {
            content: "there should only have one notification toaster",
            trigger: ".o_notification:count(1)",
        },
    ]
);

registerWebsitePreviewTour(
    "test_image_upload_progress_unsplash",
    {
        edition: true,
    },
    () => [
        ...setupSteps(),
        // 1. Check multi image upload
        {
            content: "click on dropped snippet",
            trigger: ":iframe #wrap .s_image_gallery .img",
            run: "click",
        },
        {
            content: "click on replace media to open image dialog",
            trigger: "button[data-action-id='replaceMedia']",
            run: "click",
        },
        {
            content: "search 'fox' images",
            trigger: ".o_we_search",
            run: "edit fox",
        },
        {
            content: "click on unsplash result", // note that unsplash is mocked
            trigger: ".o_we_media_dialog_img_wrapper:has(img[alt~=fox]) + .o_button_area",
            run: "click",
        },
        {
            content: "check that the upload progress bar is correctly shown",
            // ensure it is there so we are sure next step actually test something
            trigger: ".o_we_progressbar:contains('fox') .o_notification_indicator_success",
        },
        {
            content: "notification should close after 3 seconds",
            trigger: "body:not(:has(.o_we_progressbar))",
            run: "click",
        },
        {
            content: "unsplash image (mocked to logo) should have been used",
            trigger:
                ":iframe #wrap .s_image_gallery img[data-original-src^='/unsplash/HQqIOc8oYro/fox']",
            run() {
                unpatchMediaDialog();
            },
        },
    ]
);
