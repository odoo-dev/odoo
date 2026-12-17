import {
    advanceTime,
    animationFrame,
    beforeEach,
    click,
    describe,
    edit,
    expect,
    freezeTime,
    hover,
    manuallyDispatchProgrammaticEvent,
    queryAllTexts,
    queryOne,
    setInputFiles,
    test,
    waitFor,
    waitForNone,
} from "@odoo/hoot";
import { MediaManagerKanbanRenderer } from "@html_editor/views/media_manager_ir_attachment_kanban/kanban_renderer";
import { mockDate } from "@odoo/hoot-mock";
import { IMAGE_TYPE, VIDEO_TYPE } from "@html_editor/main/media/media_manager/helpers";
import {
    contains,
    editSearch,
    getFacetTexts,
    makeServerError,
    MockServer,
    onRpc,
    patchWithCleanup,
    removeFacet,
    toggleMenuItem,
    toggleSearchBarMenu,
    validateSearch,
} from "@web/../tests/web_test_helpers";
import {
    card,
    defineMediaManagerModels,
    EDITED_PARTNER_ID,
    getCardNames,
    openMediaManagerFromImageToolbar,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    PARTNER_IMAGES,
    PARTNER_WITH_IMAGE_ID,
    PNG_DATA_URL,
    TAGS,
    videoCard,
    waitForMediaManager,
    YOUTUBE_URL,
} from "./media_manager_test_helpers";

describe.current.tags("desktop");
defineMediaManagerModels();

const CARD_MENU = ".o-dropdown--kanban-record-menu";
const SIDE_PANEL = ".modal .media-manager-side-panel";

/** The media manager, inserting media in the notes of the edited partner. */
async function openMediaManager({ resId } = {}) {
    const { editor } = await openPartnerForm({ resId });
    await openMediaManagerFromPowerbox(editor);
}

async function openCardMenu(name) {
    await contains(`${card(name)} .o_dropdown_kanban button`).click();
    await waitFor(CARD_MENU);
}

/** The star is displayed when hovering the card. */
async function clickStar(name) {
    await hover(card(name));
    await click(`${card(name)} .o_record_box_star`);
    await animationFrame();
}

const FILTER_BUTTON = `${SIDE_PANEL} .media-manager-side-panel-filters button`;

async function clickSidePanelFilter(label) {
    await contains(`${FILTER_BUTTON}:contains(${label})`).click();
}

async function resetSidePanelFilters() {
    await contains(`${SIDE_PANEL} .o_media_manager_reset_filters`).click();
}

/** Type in the tags input of the opened card menu, then pick a suggestion. */
async function addTag(text, suggestion) {
    await contains(`${CARD_MENU} .o_media_tags_menu input`).click();
    await edit(text, { confirm: false });
    await contains(`.o-autocomplete--dropdown-item:contains(${suggestion})`).click();
}

function getServerAttachment(id) {
    return MockServer.env["ir.attachment"].browse(id)[0];
}

/** The upload route of the editor, creating the attachment on the server. */
function mockUploadRoute() {
    onRpc("/html_editor/attachment/add_data", async (request) => {
        const { params } = await request.json();
        expect.step(`upload ${params.name} on ${params.res_model},${params.res_id}`);
        const id = MockServer.env["ir.attachment"].create({
            name: params.name,
            mimetype: "image/png",
            type: "binary",
            res_model: params.res_model,
            res_id: params.res_id,
            local_url: PNG_DATA_URL,
            image_src: PNG_DATA_URL,
        });
        return MockServer.env["ir.attachment"].read(
            [id],
            ["name", "mimetype", "image_src", "type", "url", "public"]
        )[0];
    });
}

beforeEach(() => {
    mockDate("2026-11-17 10:00:00");
});

describe("images", () => {
    test("cards show the tags and the favorite star", async () => {
        await openMediaManager();
        expect(`${card("banner.png")} .o_media_tags .o_tag`).toHaveText("Banner");
        expect(card("banner.png")).not.toHaveClass("o_record_starred");
        expect(`${card("logo.png")} .o_media_tags`).toHaveCount(0);
        expect(card("logo.png")).toHaveClass("o_record_starred");
    });

    test("the thumbnails of the uploaded images are resized by the server", async () => {
        const { editor } = await openPartnerForm();
        const values = { mimetype: "image/png", public: true, image_src: PNG_DATA_URL };
        MockServer.env["ir.attachment"].create([
            { ...values, name: "big.png", local_url: "/web/image/50?unique=abc" },
            {
                ...values,
                name: "linked.png",
                type: "url",
                url: "/unsplash/abc/cat.png",
                local_url: "/unsplash/abc/cat.png",
            },
        ]);
        await openMediaManagerFromPowerbox(editor);
        expect(`${card("big.png")} img[alt='big.png']`).toHaveAttribute(
            "src",
            "/web/image/50?unique=abc&height=256"
        );
        expect(`${card("linked.png")} img[alt='linked.png']`).toHaveAttribute(
            "src",
            "/unsplash/abc/cat.png"
        );
    });

    test("search the images by name", async () => {
        await openMediaManager();
        await editSearch("logo");
        await validateSearch();
        expect(getCardNames()).toEqual(["logo.png"]);
    });

    test("group the images by tag", async () => {
        await openMediaManager();
        await toggleSearchBarMenu();
        await toggleMenuItem("Tags");
        expect(".modal .o_kanban_group").toHaveCount(2);
        expect(".modal .o_kanban_group:contains(Banner) img[alt='banner.png']").toHaveCount(1);
    });
});

describe("videos", () => {
    test("cards show the thumbnail of the platform, with a play icon", async () => {
        await openMediaManager();
        const youtube = videoCard("YouTube - dQw4w9WgXcQ");
        // (hoot replaces the src of the external images)
        await waitFor(`${youtube} .o_video_thumbnail img`);
        expect(`${youtube} .o_video_thumbnail img`).toHaveAttribute("alt", "YouTube - dQw4w9WgXcQ");
        expect(`${youtube} .o_video_thumbnail_play`).toHaveCount(1);
    });

    test("a platform without thumbnail only shows the play icon", async () => {
        await openMediaManager();
        const loom = videoCard("Loom - 1234abcd");
        expect(`${loom} .o_video_thumbnail_play`).toHaveCount(1);
        await animationFrame();
        expect(`${loom} .o_video_thumbnail img`).toHaveCount(0);
    });
});

describe("favorites", () => {
    test("star and unstar an image", async () => {
        await openMediaManager();
        await clickStar("banner.png");
        expect(card("banner.png")).toHaveClass("o_record_starred");
        expect(getServerAttachment(1).is_favorite).toBe(true);

        await clickStar("banner.png");
        expect(card("banner.png")).not.toHaveClass("o_record_starred");
        expect(getServerAttachment(1).is_favorite).toBe(false);
    });

    test("starring an image does not select it", async () => {
        await openMediaManager();
        await clickStar("banner.png");
        expect(".modal .o_select_button").toHaveAttribute("disabled");
    });
});

describe("side panel filters", () => {
    test("the filters of the search view are switches, all off by default", async () => {
        await openMediaManager();
        expect(queryAllTexts(FILTER_BUTTON)).toEqual([
            "My Media",
            "Favorites",
            "Last 7 Days",
            "Hide Documents",
        ]);
        expect(`${FILTER_BUTTON}.active`).toHaveCount(0);
        expect(getFacetTexts()).toEqual([]);
    });

    test("filter the favorites, then switch the filter off", async () => {
        await openMediaManager();
        await clickSidePanelFilter("Favorites");
        expect(`${FILTER_BUTTON}:contains(Favorites)`).toHaveClass("active");
        expect(getFacetTexts()).toEqual(["Favorites"]);
        // logo.webp is a favorite too, but an optimized copy: never displayed
        expect(getCardNames()).toEqual(["logo.png"]);

        await clickSidePanelFilter("Favorites");
        expect(`${FILTER_BUTTON}.active`).toHaveCount(0);
        expect(getFacetTexts()).toEqual([]);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });

    test("the media uploaded by me", async () => {
        await openMediaManager();
        await clickSidePanelFilter("My Media");
        expect(getCardNames()).toEqual(["banner.png", "logo.png", "link.png"]);
    });

    test("the media uploaded in the last 7 days", async () => {
        onRpc("ir.attachment", "web_search_read", ({ kwargs }) => {
            const isFiltered = JSON.stringify(kwargs.domain).includes('["create_date",">","-7d"]');
            expect.step(isFiltered ? "last 7 days" : "all");
        });
        await openMediaManager();
        await clickSidePanelFilter("Last 7 Days");
        // (the relative dates are only computed by the server)
        await expect.waitForSteps(["all", "last 7 days"]);
    });

    test("the filters are also in the search menu", async () => {
        await openMediaManager();
        await toggleSearchBarMenu();
        await toggleMenuItem("Favorites");
        expect(`${FILTER_BUTTON}:contains(Favorites)`).toHaveClass("active");
    });

    test("reset the side panel filters and tags, but not the rest of the search", async () => {
        await openMediaManager();
        await editSearch("png");
        await validateSearch();
        await clickSidePanelFilter("My Media");
        await clickSidePanelFilter("Favorites");
        await contains(
            `${SIDE_PANEL} .media-manager-side-panel-tags button:contains(Logo)`
        ).click();
        expect(getFacetTexts()).toHaveLength(4);

        await resetSidePanelFilters();
        expect(`${FILTER_BUTTON}.active`).toHaveCount(0);
        expect(`${SIDE_PANEL} .media-manager-side-panel-tags button.active`).toHaveCount(0);
        expect(getFacetTexts()).toEqual(["Attachment\npng"]);
    });
});

describe("side panel tags", () => {
    const TAG_BUTTON = `${SIDE_PANEL} .media-manager-side-panel-tags button`;
    const tagButton = (name) => `${TAG_BUTTON}:contains(${name})`;

    /** The media manager, with logo.png tagged "Logo" too. */
    async function openMediaManagerWithTags() {
        const { editor } = await openPartnerForm();
        MockServer.env["ir.attachment"].write([2], { media_tag_ids: [[4, TAGS.logo]] });
        await openMediaManagerFromPowerbox(editor);
    }

    test("the tags are switches, all off by default", async () => {
        await openMediaManager();
        expect(queryAllTexts(TAG_BUTTON)).toEqual(["Banner", "Logo"]);
        expect(`${TAG_BUTTON}.active`).toHaveCount(0);
        expect(getFacetTexts()).toEqual([]);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });

    test("switch several tags on and off: the media with any of them are listed", async () => {
        await openMediaManagerWithTags();
        await contains(tagButton("Banner")).click();
        expect(tagButton("Banner")).toHaveClass("active");
        expect(getFacetTexts()).toEqual(["Banner"]);
        expect(getCardNames()).toEqual(["banner.png"]);

        await contains(tagButton("Logo")).click();
        expect(`${TAG_BUTTON}.active`).toHaveCount(2);
        expect(getFacetTexts()).toEqual(["Banner\nor\nLogo"]);
        expect(getCardNames()).toEqual(["banner.png", "logo.png"]);

        await contains(tagButton("Banner")).click();
        expect(tagButton("Banner")).not.toHaveClass("active");
        expect(tagButton("Logo")).toHaveClass("active");
        expect(getFacetTexts()).toEqual(["Logo"]);
        expect(getCardNames()).toEqual(["logo.png"]);

        await contains(tagButton("Logo")).click();
        expect(`${TAG_BUTTON}.active`).toHaveCount(0);
        expect(getFacetTexts()).toEqual([]);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });

    test("removing the facet of the tags switches them off", async () => {
        await openMediaManagerWithTags();
        await contains(tagButton("Banner")).click();
        await contains(tagButton("Logo")).click();
        await removeFacet("Banner or Logo");
        expect(`${TAG_BUTTON}.active`).toHaveCount(0);
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });

    test("a tag created from a card menu is added to the switches", async () => {
        await openMediaManager();
        await contains(tagButton("Banner")).click();
        await openCardMenu("banner.png");
        await addTag("Hero", "Create");
        await waitFor(tagButton("Hero"));
        expect(queryAllTexts(TAG_BUTTON)).toEqual(["Banner", "Hero", "Logo"]);
        // the switches already on stay on
        expect(tagButton("Banner")).toHaveClass("active");

        await contains(tagButton("Hero")).click();
        expect(getFacetTexts()).toEqual(["Banner\nor\nHero"]);
        expect(getCardNames()).toEqual(["banner.png"]);
    });
});

describe("card menu", () => {
    test("opening the menu does not select the image", async () => {
        await openMediaManager();
        await openCardMenu("banner.png");
        expect(".modal .o_select_button").toHaveAttribute("disabled");
    });

    test("preview an image", async () => {
        await openMediaManager();
        await openCardMenu("logo.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Preview image)`).click();
        await waitFor(".o-FileViewer");
        expect(".o-FileViewer-header").toHaveText(/logo\.png/);
        expect(".o-FileViewer img").toHaveCount(1);
    });

    test("delete an image, after confirmation", async () => {
        onRpc("/html_editor/attachment/remove", async (request) => {
            const { params } = await request.json();
            expect.step(`remove ${params.ids}`);
            MockServer.env["ir.attachment"].unlink(params.ids);
            return {};
        });
        await openMediaManager();
        await openCardMenu("banner.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Delete)`).click();
        expect(getCardNames()).toEqual(PARTNER_IMAGES);

        await contains(".modal-footer button:contains(Delete)").click();
        expect(getCardNames()).toEqual(["logo.png", "partner.jpg", "link.png"]);
        expect(MockServer.env["ir.attachment"].search([["id", "=", 1]])).toEqual([]);
        expect.verifySteps(["remove 1"]);
    });

    test("an image used in a view is not deleted: the views are listed", async () => {
        onRpc("/html_editor/attachment/remove", () => ({ 1: [{ id: 7, name: "Home page" }] }));
        await openMediaManager();
        await openCardMenu("banner.png");
        await contains(`${CARD_MENU} .dropdown-item:contains(Delete)`).click();
        await contains(".modal-footer button:contains(Delete)").click();
        await waitFor(".modal:contains(Home page)");
        expect(getCardNames()).toEqual(PARTNER_IMAGES);
    });
});

describe("tags", () => {
    // The kanban view is readonly, but the tags of the card menu are editable
    // and saved right away.

    test("add an existing tag", async () => {
        await openMediaManager();
        await openCardMenu("logo.png");
        await addTag("Log", "Logo");
        expect(getServerAttachment(2).media_tag_ids).toEqual([TAGS.logo]);
        expect(`${card("logo.png")} .o_media_tags .o_tag`).toHaveText("Logo");
    });

    test("create a tag (quick create only)", async () => {
        await openMediaManager();
        await openCardMenu("logo.png");
        await contains(`${CARD_MENU} .o_media_tags_menu input`).click();
        await edit("Hero", { confirm: false });
        await waitFor(".o-autocomplete--dropdown-item:contains(Create)");
        expect(".o-autocomplete--dropdown-item:contains(Create and edit)").toHaveCount(0);

        await contains(".o-autocomplete--dropdown-item:contains(Create)").click();
        const [hero] = MockServer.env["html_editor.media.tag"].search([["name", "=", "Hero"]]);
        expect(getServerAttachment(2).media_tag_ids).toEqual([hero]);
        await waitFor(`${card("logo.png")} .o_media_tags .o_tag:contains(Hero)`);
    });

    test("remove a tag", async () => {
        await openMediaManager();
        await openCardMenu("banner.png");
        await contains(`${CARD_MENU} .o_media_tags_menu .o_tag .o_delete`).click();
        expect(getServerAttachment(1).media_tag_ids).toEqual([]);
        expect(`${card("banner.png")} .o_media_tags`).toHaveCount(0);
    });

    test("saving does not reload the card: the input keeps the focus while typing", async () => {
        await openMediaManager();
        await openCardMenu("logo.png");
        await contains(`${CARD_MENU} .o_media_tags_menu input`).click();
        await edit("B", { confirm: false });
        await animationFrame();
        await edit("Ba", { confirm: false });
        await animationFrame();
        expect(`${CARD_MENU} .o_media_tags_menu input`).toBeFocused();
        expect(`${CARD_MENU} .o_media_tags_menu input`).toHaveValue("Ba");
    });
});

describe("upload", () => {
    test("upload an image: it is attached to the edited record and displayed", async () => {
        mockUploadRoute();
        await openMediaManager();
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([new File(["x"], "uploaded.png", { type: "image/png" })]);
        await expect.waitForSteps([`upload uploaded.png on res.partner,${EDITED_PARTNER_ID}`]);
        await waitFor(card("uploaded.png"));
    });

    test("upload: several files can be chosen at once", async () => {
        await openMediaManager();
        expect(`${SIDE_PANEL} .o_file_input`).toHaveAttribute("multiple");
    });

    test("upload an image for a new record", async () => {
        mockUploadRoute();
        await openMediaManager({ resId: false });
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([new File(["x"], "uploaded.png", { type: "image/png" })]);
        await expect.waitForSteps(["upload uploaded.png on res.partner,false"]);
        // not linked to the record until it is saved, but listed
        await waitFor(card("uploaded.png"));
    });

    test("replace an image: the uploaded one is chosen right away", async () => {
        mockUploadRoute();
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([new File(["x"], "uploaded.png", { type: "image/png" })]);
        await expect.waitForSteps([`upload uploaded.png on res.partner,${PARTNER_WITH_IMAGE_ID}`]);
        await waitForNone(".modal");
        const [{ id }] = MockServer.env["ir.attachment"].search_read([
            ["name", "=", "uploaded.png"],
        ]);
        expect(".odoo-editor-editable img").toHaveCount(1);
        expect(".odoo-editor-editable img").toHaveAttribute("data-attachment-id", String(id));
    });

    test("replace an image: the user chooses among several uploaded ones", async () => {
        mockUploadRoute();
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        await contains(`${SIDE_PANEL} button:contains(Upload)`).click();
        await setInputFiles([
            new File(["x"], "first.png", { type: "image/png" }),
            new File(["xy"], "second.png", { type: "image/png" }),
        ]);
        await expect.waitForSteps([
            `upload first.png on res.partner,${PARTNER_WITH_IMAGE_ID}`,
            `upload second.png on res.partner,${PARTNER_WITH_IMAGE_ID}`,
        ]);
        await waitFor(card("second.png"));
        expect(card("first.png")).toHaveCount(1);
        expect(".odoo-editor-editable img").toHaveAttribute("alt", "old");
    });

    test("drop files to replace an image: only the images are uploaded", async () => {
        mockUploadRoute();
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        const dataTransfer = new DataTransfer();
        dataTransfer.items.add(new File(["x"], "dropped.png", { type: "image/png" }));
        dataTransfer.items.add(new File(["x"], "dropped.pdf", { type: "application/pdf" }));
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .o_kanban_renderer"),
            "dragenter",
            {
                dataTransfer,
            }
        );
        await animationFrame();
        expect(".modal .media-manager-drop-zone").toHaveClass("active");

        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .media-manager-drop-zone"),
            "drop",
            { dataTransfer }
        );
        await expect.waitForSteps([`upload dropped.png on res.partner,${PARTNER_WITH_IMAGE_ID}`]);
        // a single image is expected: it is chosen right away
        await waitForNone(".modal");
        expect(".odoo-editor-editable img").not.toHaveAttribute("alt", "old");
    });

    test("drop an element of the page: nothing is uploaded", async () => {
        mockUploadRoute();
        await openMediaManager();
        // e.g. the image of a card
        const dataTransfer = new DataTransfer();
        dataTransfer.setData("text/uri-list", "/web/image/1");
        dataTransfer.setData("text/html", '<img src="/web/image/1">');
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .o_kanban_renderer"),
            "dragenter",
            {
                dataTransfer,
            }
        );
        await animationFrame();
        expect(".modal .media-manager-drop-zone").not.toHaveClass("active");
        await manuallyDispatchProgrammaticEvent(
            queryOne(".modal .media-manager-drop-zone"),
            "drop",
            { dataTransfer }
        );
        await animationFrame();
        expect.verifySteps([]);
    });

    test("import from an invalid url", async () => {
        onRpc("/html_editor/attachment/add_url", () => expect.step("add_url"));
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toBeFocused();

        await contains(`${SIDE_PANEL} input[name=url]`).edit("not_an_url", { confirm: false });
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        await waitFor(".o_notification:contains(The provided URL is not valid.)");
        expect.verifySteps([]);
    });

    test("import a video from the url of a platform", async () => {
        onRpc("/html_editor/attachment/add_url", async (request) => {
            const { params } = await request.json();
            expect.step("add_url");
            expect(params).toEqual({
                url: YOUTUBE_URL,
                res_model: "res.partner",
                res_id: EDITED_PARTNER_ID,
                name: "YouTube - dQw4w9WgXcQ",
                mimetype: "video/x-youtube",
            });
            return {};
        });
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toHaveAttribute("placeholder", "Video url...");
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveClass("btn-primary");
        expect(`${SIDE_PANEL} .btn-import-url`).toHaveClass("btn-secondary");
        await contains(`${SIDE_PANEL} input[name=url]`).edit(YOUTUBE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        expect.verifySteps(["add_url"]);
    });

    test("after importing a link, the url input is empty and has no status", async () => {
        onRpc("/html_editor/attachment/add_url", () => ({}));
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(YOUTUBE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await animationFrame();
        expect(`${SIDE_PANEL} input[name=url]`).not.toBeVisible();

        // import another link
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toHaveValue("");
        expect(`${SIDE_PANEL} input[name=url]`).toBeEnabled();
        expect(`${SIDE_PANEL} .o_we_url_success`).toHaveCount(0);
    });

    test("a loader is displayed and the button disabled while a link is imported", async () => {
        const uploadDone = Promise.withResolvers();
        onRpc("/html_editor/attachment/add_url", async () => {
            expect.step("add_url");
            await uploadDone.promise;
            return {};
        });
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(YOUTUBE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toBeEnabled();

        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await expect.waitForSteps(["add_url"]);
        await animationFrame();
        expect(`${SIDE_PANEL} .o_we_url_loading`).toHaveCount(1);
        expect(`${SIDE_PANEL} .btn-import-video-url`).not.toBeEnabled();
        expect(`${SIDE_PANEL} .btn-import-url`).not.toBeEnabled();

        uploadDone.resolve();
        await waitForNone(`${SIDE_PANEL} .o_we_url_loading`);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toBeEnabled();
        expect(`${SIDE_PANEL} .btn-import-url`).toBeEnabled();
        expect(`${SIDE_PANEL} input[name=url]`).not.toBeVisible();
    });

    test("the url can be corrected when its import fails on the server", async () => {
        expect.errors(1);
        onRpc("/html_editor/attachment/add_url", () => {
            throw makeServerError({ message: "Unreachable" });
        });
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(YOUTUBE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await waitFor(".o_error_dialog");
        expect.verifyErrors(["Unreachable"]);
        expect(`${SIDE_PANEL} input[name=url]`).toHaveValue(YOUTUBE_URL);
        expect(`${SIDE_PANEL} input[name=url]`).toBeEnabled();
    });

    test("a slow validation does not replace the status of the last typed url", async () => {
        const validations = {
            "https://slow.com/a.png": Promise.withResolvers(),
            "https://fast.com/b.png": Promise.withResolvers(),
        };
        patchWithCleanup(MediaManagerKanbanRenderer.prototype, {
            validateUrl: (url) => validations[url].promise,
        });
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        freezeTime();
        for (const url of Object.keys(validations)) {
            await contains(`${SIDE_PANEL} input[name=url]`).edit(url, { confirm: false });
            await advanceTime(500);
        }
        validations["https://fast.com/b.png"].resolve({
            isValidUrl: true,
            isValidImageFormat: true,
            videoMatch: null,
        });
        await animationFrame();
        expect(`${SIDE_PANEL} .o_we_url_success`).toHaveCount(1);

        validations["https://slow.com/a.png"].resolve({
            isValidUrl: false,
            isValidImageFormat: false,
            videoMatch: null,
        });
        await animationFrame();
        expect(`${SIDE_PANEL} .o_we_url_success`).toHaveCount(1);
    });

    test("an image url is checked and imported with its query string", async () => {
        const url = "https://example.com/image?format=png&signature=abc";
        const originalFetch = window.fetch;
        patchWithCleanup(window, {
            Image: class {
                set src(src) {
                    Promise.resolve().then(() => (src === url ? this.onload() : this.onerror()));
                }
            },
            fetch: (input, ...args) =>
                input === url
                    ? Promise.reject(new TypeError("CORS"))
                    : originalFetch(input, ...args),
        });
        onRpc("/html_editor/attachment/add_url", async (request) => {
            const { params } = await request.json();
            expect.step(`add_url ${params.url} is_media=${params.is_media}`);
            return {};
        });
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(url, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        await expect.waitForSteps([`add_url ${url} is_media=true`]);
    });

    test("switch the url input from an image link to a video link", async () => {
        onRpc("/html_editor/attachment/add_url", () => expect.step("add_url"));
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toHaveAttribute("placeholder", "Image url...");
        await contains(`${SIDE_PANEL} input[name=url]`).edit(YOUTUBE_URL, { confirm: false });
        // the other button switches the input, it does not import the link
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        expect(`${SIDE_PANEL} input[name=url]`).toHaveAttribute("placeholder", "Video url...");
        expect(`${SIDE_PANEL} input[name=url]`).toHaveValue(YOUTUBE_URL);
        expect.verifySteps([]);
    });

    test("the media types and the multi selection are given by the params", async () => {
        const { editor } = await openPartnerForm();
        editor.shared.media.openMediaDialog({
            allowedMediaTypes: [VIDEO_TYPE],
            multiSelect: false,
        });
        await waitForMediaManager();
        expect(getCardNames()).toEqual([]);
        expect(".modal .o_select_button").toHaveCount(0);
        expect(`${SIDE_PANEL} button:contains(Upload)`).toHaveCount(0);
        expect(`${SIDE_PANEL} .btn-import-url`).toHaveCount(0);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveCount(1);
    });

    test("the filters active by default are given by the params", async () => {
        const { editor } = await openPartnerForm();
        editor.shared.media.openMediaDialog({
            allowedMediaTypes: [IMAGE_TYPE],
            searchDefaults: { my_media_filter: 1 },
        });
        await waitForMediaManager();
        expect(getFacetTexts()).toEqual(["My Media"]);
        // partner.jpg was created by OdooBot
        expect(getCardNames()).toEqual(["banner.png", "logo.png", "link.png"]);
    });

    test("no video link to import when replacing an image", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_IMAGE_ID });
        await openMediaManagerFromImageToolbar("img[alt='old']");
        expect(`${SIDE_PANEL} .btn-import-url`).toHaveCount(1);
        expect(`${SIDE_PANEL} .btn-import-video-url`).toHaveCount(0);
    });
});
