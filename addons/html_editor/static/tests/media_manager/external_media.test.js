import { describe, expect, queryAll, test, waitForNone } from "@odoo/hoot";
import { contains, editSearch, onRpc, validateSearch } from "@web/../tests/web_test_helpers";
import {
    externalMediaSources,
    interleave,
} from "@html_editor/views/media_manager_ir_attachment_kanban/external_media";
import { VIDEO_TYPE } from "@html_editor/main/media/media_manager/helpers";
import {
    card,
    defineMediaManagerModels,
    getCardNames,
    openMediaManagerFromImageToolbar,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    PARTNER_WITH_IMAGE_ID,
    PNG_DATA_URL,
    waitForMediaManager,
} from "./media_manager_test_helpers";

describe.current.tags("desktop");
defineMediaManagerModels();

const NOTES = "[name='comment'] .odoo-editor-editable";
const EXTERNAL_CARD = ".modal .o_media_manager_external_card";

/** The media library sends two illustrations for any searched text. */
function mockMediaLibrary() {
    onRpc("/html_editor/media_library_search", () => {
        expect.step("media library search");
        return {
            results: 2,
            media: [
                { id: 1, thumbnail_url: PNG_DATA_URL, tooltip: "library 1", author: "Alice" },
                { id: 2, thumbnail_url: PNG_DATA_URL, tooltip: "library 2", author: "Bob" },
            ],
        };
    });
    onRpc("/html_editor/save_library_media", async (request) => {
        const { params } = await request.json();
        const ids = Object.keys(params.media);
        expect.step(`save library media ${ids} (${params.media[ids[0]].query})`);
        // the order of the media library, not that of the request
        return ids.reverse().map((id) => ({
            id: 100 + parseInt(id),
            library_media_id: id,
            name: `library_${id}.png`,
            mimetype: "image/png",
            image_src: PNG_DATA_URL,
        }));
    });
}

/** Add a source of photos, sending three photos for any searched text. */
function addPhotoSource() {
    const photos = [1, 2, 3].map((id) => ({
        id: String(id),
        source: "photos",
        thumbnailUrl: PNG_DATA_URL,
        name: `photo ${id}`,
    }));
    externalMediaSources.add(
        "photos",
        {
            async search(query, offset) {
                expect.step(`photos search ${query} ${offset}`);
                return { media: offset ? [] : photos, hasMore: false };
            },
            async save(media) {
                expect.step(`save photos ${media.map((item) => item.id).join(",")}`);
                return media.map((item) => ({
                    id: 200 + parseInt(item.id),
                    name: `photo_${item.id}.png`,
                    mimetype: "image/png",
                    image_src: PNG_DATA_URL,
                }));
            },
        },
        { sequence: 10 }
    );
    // the registry is shared by the tests
    return () => externalMediaSources.remove("photos");
}

async function search(text) {
    await editSearch(text);
    await validateSearch();
}

function getExternalCardNames() {
    return queryAll(`${EXTERNAL_CARD} img`).map((img) => img.alt);
}

/** @returns {number[]} the attachments of the images of the notes */
function getInsertedImageIds() {
    return queryAll(`${NOTES} img`).map((img) => parseInt(img.dataset.attachmentId));
}

test("the results of each source are mixed: one of each in turn", () => {
    expect(interleave([["a1", "a2", "a3"], ["b1"], []])).toEqual(["a1", "b1", "a2", "a3"]);
});

test("a searched text lists the external media after the attachments", async () => {
    mockMediaLibrary();
    const removeSource = addPhotoSource();
    try {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        expect(EXTERNAL_CARD).toHaveCount(0);
        expect.verifySteps([]);

        await search("logo");
        expect(getCardNames()).toEqual(["logo.png"]);
        // the photos first (sequence 10), then the media library (20)
        expect(getExternalCardNames()).toEqual([
            "photo 1",
            "library 1",
            "photo 2",
            "library 2",
            "photo 3",
        ]);
        expect.verifySteps(["photos search logo 0", "media library search"]);
        expect(`${EXTERNAL_CARD}:first ~ .o_kanban_record:not(.o_kanban_ghost)`).toHaveCount(0);
    } finally {
        removeSource();
    }
});

test("the filters alone do not search the external sources", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await contains(".modal .media-manager-side-panel-filters button:contains(Favorites)").click();
    expect(getCardNames()).toEqual(["logo.png"]);
    expect(EXTERNAL_CARD).toHaveCount(0);
    expect.verifySteps([]);
});

test("removing the searched text removes the external media", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await search("logo");
    expect(getExternalCardNames()).toEqual(["library 1", "library 2"]);
    expect.verifySteps(["media library search"]);

    await contains(".modal .o_searchview .o_facet_remove").click();
    expect(EXTERNAL_CARD).toHaveCount(0);
    expect.verifySteps([]);
});

test("without the option, a searched text only lists the attachments", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    editor.shared.media.openMediaDialog({ useMediaLibrary: false });
    await waitForMediaManager();
    await search("logo");
    expect(getCardNames()).toEqual(["logo.png"]);
    expect(EXTERNAL_CARD).toHaveCount(0);
    expect.verifySteps([]);
});

test("the external media are not searched when only videos can be chosen", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    editor.shared.media.openMediaDialog({
        allowedMediaTypes: [VIDEO_TYPE],
        useMediaLibrary: true,
    });
    await waitForMediaManager();
    await search("logo");
    expect(EXTERNAL_CARD).toHaveCount(0);
    expect.verifySteps([]);
});

test("the duplicates sent by a source are listed once", async () => {
    const photo = (id) => ({
        id,
        source: "duplicates",
        thumbnailUrl: PNG_DATA_URL,
        name: `photo ${id}`,
    });
    const pages = { 0: ["1", "2", "2"], 3: ["2", "3"] };
    onRpc("/html_editor/media_library_search", () => ({ media: [], results: 0 }));
    externalMediaSources.add("duplicates", {
        async search(query, offset) {
            expect.step(`search from ${offset}`);
            return { media: pages[offset].map(photo), hasMore: offset === 0 };
        },
        save: async () => [],
    });
    try {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await search("logo");
        expect(getExternalCardNames()).toEqual(["photo 1", "photo 2"]);

        await contains(".modal .o_media_manager_external_load_more button").click();
        expect(getExternalCardNames()).toEqual(["photo 1", "photo 2", "photo 3"]);
        // the next results follow those received, duplicates included
        expect.verifySteps(["search from 0", "search from 3"]);
    } finally {
        externalMediaSources.remove("duplicates");
    }
});

test("choosing an external media to replace an image saves it, then inserts it", async () => {
    mockMediaLibrary();
    await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
    await openMediaManagerFromImageToolbar();
    await search("logo");
    expect.verifySteps(["media library search"]);

    await contains(`${EXTERNAL_CARD}[title='library 2']`).click();
    await waitForNone(".modal");
    expect.verifySteps(["save library media 2 (logo)"]);
    expect(`${NOTES} img`).toHaveCount(1);
    expect(`${NOTES} img`).toHaveAttribute("data-attachment-id", "102");
});

test("insert attachments and external media together", async () => {
    mockMediaLibrary();
    const removeSource = addPhotoSource();
    try {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await search("logo");
        expect.verifySteps(["photos search logo 0", "media library search"]);
        expect(".modal .o_select_button").toHaveAttribute("disabled");

        await contains(`${EXTERNAL_CARD}[title='photo 2']`).click();
        expect(`${EXTERNAL_CARD}[title='photo 2']`).toHaveClass("o_record_selected");
        expect(".modal .o_select_button").not.toHaveAttribute("disabled");
        await contains(`${card("logo.png")} .o_kanban_image`).click();
        await contains(`${EXTERNAL_CARD}[title='library 1']`).click();
        await contains(".modal .o_select_button").click();
        await waitForNone(".modal");
        expect.verifySteps(["save photos 2", "save library media 1 (logo)"]);
        // in the order of the cards, as the attachments
        expect(getInsertedImageIds()).toEqual([2, 101, 202]);
    } finally {
        removeSource();
    }
});

test("the external media are given to a custom save as the attachments", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    editor.shared.media.openMediaDialog({
        save: (el, [record]) => expect.step(`saved ${record.name}`),
    });
    await waitForMediaManager();
    await search("logo");
    await contains(`${EXTERNAL_CARD}[title='library 1']`).click();
    await waitForNone(".modal");
    expect.verifySteps([
        "media library search",
        "save library media 1 (logo)",
        "saved library_1.png",
    ]);
});

test("several media of the library are saved in one call, and inserted in order", async () => {
    mockMediaLibrary();
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await search("logo");
    await contains(`${EXTERNAL_CARD}[title='library 1']`).click();
    await contains(`${EXTERNAL_CARD}[title='library 2']`).click();
    await contains(".modal .o_select_button").click();
    await waitForNone(".modal");
    expect.verifySteps(["media library search", "save library media 1,2 (logo)"]);
    // each media is inserted after the previous one
    expect(getInsertedImageIds()).toEqual([101, 102]);
});

test("an error of a source is displayed instead of its results", async () => {
    mockMediaLibrary();
    externalMediaSources.add("broken", {
        async search() {
            return {
                media: [],
                hasMore: false,
                error: { title: "Set me up", subtitle: "I need a key" },
            };
        },
        async save() {
            return [];
        },
    });
    try {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await search("logo");
        expect.verifySteps(["media library search"]);
        expect(".modal .o_media_manager_external_error").toHaveText(/Set me up\s+I need a key/);
        expect(getExternalCardNames()).toEqual(["library 1", "library 2"]);
    } finally {
        externalMediaSources.remove("broken");
    }
});
