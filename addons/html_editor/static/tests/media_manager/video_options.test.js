import {
    beforeEach,
    describe,
    expect,
    hover,
    queryAll,
    queryAllTexts,
    queryOne,
    test,
    press,
    waitFor,
    waitForNone,
    waitUntil,
} from "@odoo/hoot";
import { contains, MockServer, onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { PLATFORMS } from "@html_editor/main/media/video/video_providers";
import { VideoFile } from "@html_editor/main/media/video/providers/video_file";
import { NO_EMBEDDED_COMPONENTS_FALLBACK_PLUGINS } from "@html_editor/plugin_sets";
import { setupEditor } from "../_helpers/editor";
import { expectElementCount } from "../_helpers/ui_expectations";
import { insertText } from "../_helpers/user_actions";
import {
    CARD,
    defineMediaManagerModels,
    EDITED_PARTNER_ID,
    getCardNames,
    openMediaManagerFromPowerbox,
    openPartnerForm,
    PARTNER_WITH_EMBEDDED_VIDEO_ID,
    PARTNER_WITH_VIDEO_ID,
    VIDEO_CARD,
    videoCard,
    waitForMediaManager,
    YOUTUBE_URL,
} from "./media_manager_test_helpers";

defineMediaManagerModels();

const YOUTUBE_PLAYLIST_URL = "https://www.youtube.com/playlist?list=playlistId";

const NOTES = "[name='comment'] .odoo-editor-editable";
const DIALOG = ".modal .o_video_options_dialog";
const EMBEDDED_VIDEO = `${NOTES} [data-embedded='video']`;
const SIDE_PANEL = ".modal .media-manager-side-panel";

/** The notes of the partner, in an editor without the embedded components. */
const NO_EMBEDDED_COMPONENTS_ARCH = /* xml */ `
    <form>
        <field name="name"/>
        <field name="comment" widget="html" options="{'embedded_components': False, 'allowVideo': True}"/>
    </form>`;

/** @param {string} id */
function option(id) {
    return `${DIALOG} [data-option='${id}']`;
}

/** @param {string} id */
async function toggleOption(id) {
    await contains(`${option(id)} input[type=checkbox]`).click();
}

/** The props of the embedded video of the notes (the html field has the embedded components). */
function getEmbeddedVideoProps() {
    return JSON.parse(queryOne(EMBEDDED_VIDEO).dataset.embeddedProps);
}

/** Choose the YouTube video in the media manager: its options are displayed. */
async function chooseYoutubeVideo() {
    const { editor } = await openPartnerForm();
    await openMediaManagerFromPowerbox(editor);
    await chooseVideoCard("YouTube - dQw4w9WgXcQ");
}

/** @param {string} name */
async function chooseVideoCard(name) {
    await contains(`${videoCard(name)} .o_kanban_image`).click();
    await contains(".modal .o_select_button:enabled").click();
    await waitFor(DIALOG);
}

/** The route importing a link, creating the attachment of the edited partner. */
function mockAddUrlRoute() {
    onRpc("/html_editor/attachment/add_url", async (request) => {
        const { params } = await request.json();
        const id = MockServer.env["ir.attachment"].create({
            name: params.name,
            mimetype: params.mimetype,
            type: "url",
            url: params.url,
            local_url: params.url,
            res_model: params.res_model,
            res_id: params.res_id,
        });
        return MockServer.env["ir.attachment"].read([id], ["name", "mimetype", "url"])[0];
    });
}

/**
 * In the opened media manager, import the link of a video: its card is
 * displayed.
 *
 * @param {string} url
 * @returns {Promise<string>} the name of the card
 */
async function importVideoLink(url) {
    await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
    await contains(`${SIDE_PANEL} input[name=url]`).edit(url, { confirm: false });
    await waitFor(`${SIDE_PANEL} .o_we_url_success`);
    await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
    const name = await waitUntil(
        () => MockServer.env["ir.attachment"].search_read([["url", "=", url]], ["name"])[0]?.name
    );
    await waitFor(videoCard(name));
    return name;
}

/**
 * Import the link of a video in the media manager, choose it and insert it
 * with its default options.
 *
 * @param {string} url
 * @param {Object} [params]
 * @param {string} [params.arch] see `openPartnerForm`
 */
async function insertVideoLink(url, { arch } = {}) {
    mockAddUrlRoute();
    const { editor } = await openPartnerForm({ arch });
    await openMediaManagerFromPowerbox(editor);
    const name = await importVideoLink(url);
    await chooseVideoCard(name);
    await contains(`${DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
    await waitForNone(".modal");
}

describe("insert a video", () => {
    describe.current.tags("desktop");

    test("the options of the platform are displayed with a preview", async () => {
        await chooseYoutubeVideo();
        expect(`${DIALOG} .modal-title`).toHaveText("YouTube");
        expect(`${DIALOG} iframe`).toHaveAttribute("title", "Video preview");
        expect(
            [...document.querySelectorAll(`${DIALOG} [data-option]`)].map((el) => el.dataset.option)
        ).toEqual([
            "autoplay",
            "loop",
            "hideControls",
            "hideFullscreen",
            "isVertical",
            "startFrom",
        ]);
        // (hoot empties the src of the external iframes)
        expect(`${DIALOG} .o_video_options_preview iframe`).toHaveCount(1);
    });

    test("insert it with the chosen options", async () => {
        await chooseYoutubeVideo();
        await toggleOption("autoplay");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
        await waitFor(EMBEDDED_VIDEO);
        expect(".modal").toHaveCount(0);
        expect(getEmbeddedVideoProps()).toMatchObject({
            baseUrl: YOUTUBE_URL,
            platform: "youtube",
            videoId: "dQw4w9WgXcQ",
            params: { autoplay: true, muted: true, loop: false },
        });
        // the class of the videos of an editor without the embedded components
        expect(EMBEDDED_VIDEO).not.toHaveClass("media_iframe_video");
    });

    test("insert it with all the options, they are displayed when editing it", async () => {
        const activeOptions = ["autoplay", "loop", "hideFullscreen", "isVertical", "startFrom"];
        await chooseYoutubeVideo();
        for (const id of activeOptions) {
            await toggleOption(id);
            expect(`${option(id)} input[type=checkbox]`).toBeChecked();
        }
        await contains(`${option("startFrom")} input[type=text]`).edit("1:15");
        expect(`${option("startFrom")} input[type=text]`).toHaveValue("1:15");
        // a number of seconds
        await contains(`${option("startFrom")} input[type=text]`).edit("83");
        expect(`${option("startFrom")} input[type=text]`).toHaveValue("1:23");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
        await waitFor(`${EMBEDDED_VIDEO} iframe`);
        expect(getEmbeddedVideoProps().params).toMatchObject({
            autoplay: true,
            loop: true,
            hideControls: false,
            hideFullscreen: true,
            isVertical: true,
            startFrom: 83,
        });
        // (hoot moves the src of the iframes of the templates to data-src)
        expect(`${EMBEDDED_VIDEO} iframe`).toHaveAttribute(
            "data-src",
            "https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1&enablejsapi=1&fs=0&loop=1&mute=1&playlist=dQw4w9WgXcQ&rel=0&start=83"
        );

        await openEmbeddedVideoMenu();
        await contains(".video-edit-options-button").click();
        await waitFor(DIALOG);
        const checkedOptions = queryAll(`${DIALOG} [data-option]:has(input:checked)`).map(
            (el) => el.dataset.option
        );
        expect(checkedOptions).toEqual(activeOptions);
        expect(`${option("hideControls")} input[type=checkbox]`).not.toBeChecked();
    });

    test("turning the loop off removes the playlist from the url", async () => {
        mockAddUrlRoute();
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        const name = await importVideoLink(
            "https://www.youtube.com/embed/qAgW3oG7Zmc?loop=1&playlist=qAgW3oG7Zmc"
        );
        await chooseVideoCard(name);
        const preview = `${DIALOG} .o_video_options_preview iframe`;
        expect(`${option("loop")} input[type=checkbox]`).toBeChecked();
        expect(preview).toHaveAttribute("data-src", /playlist=qAgW3oG7Zmc/);

        await toggleOption("loop");
        expect(`${option("loop")} input[type=checkbox]`).not.toBeChecked();
        expect(preview).not.toHaveAttribute("data-src", /playlist=/);
        expect(preview).not.toHaveAttribute("data-src", /loop=/);
    });

    test("hiding the controls hides the fullscreen option", async () => {
        await chooseYoutubeVideo();
        await toggleOption("hideControls");
        expect(option("hideFullscreen")).toHaveCount(0);
        await toggleOption("hideControls");
        expect(option("hideFullscreen")).toHaveCount(1);
    });

    test("set the start time", async () => {
        await chooseYoutubeVideo();
        expect(`${option("startFrom")} input[type=text]`).toHaveCount(0);
        await toggleOption("startFrom");
        expect(`${option("startFrom")} input[type=text]`).toHaveValue("0:00");
        await contains(`${option("startFrom")} input[type=text]`).edit("1:30");
        await contains(`${DIALOG} .modal-footer .btn-primary`).click();
        await waitFor(EMBEDDED_VIDEO);
        expect(getEmbeddedVideoProps().params.startFrom).toBe(90);
    });

    test("discarding the options inserts nothing", async () => {
        await chooseYoutubeVideo();
        await contains(`${DIALOG} .modal-footer .btn-secondary:contains(Discard)`).click();
        await waitForNone(".modal");
        expect(EMBEDDED_VIDEO).toHaveCount(0);
    });

    test("discarding the options of a video still inserts the other chosen ones", async () => {
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
        await contains(`${videoCard("Loom - 1234abcd")} .o_kanban_image`).click();
        await contains(".modal .o_select_button:enabled").click();
        // one options dialog per video, in the order of the cards
        const discardedPlatform = (await waitFor(`${DIALOG} .modal-title`)).textContent;
        await contains(`${DIALOG} .modal-footer .btn-secondary:contains(Discard)`).click();
        await waitFor(`${DIALOG} .modal-title:not(:contains(${discardedPlatform}))`);
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
        await waitForNone(".modal");
        expect(EMBEDDED_VIDEO).toHaveCount(1);
        expect(getEmbeddedVideoProps().platform).not.toBe(discardedPlatform.toLowerCase());
    });
});

describe("import a video link", () => {
    describe.current.tags("desktop");

    beforeEach(() => {
        // the thumbnail of the Vimeo videos
        onRpc("https://vimeo.com/api/oembed.json", () => ({ thumbnail_url: "" }));
    });

    test("only the links of the video platforms can be imported", async () => {
        mockAddUrlRoute();
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit("not a url", { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_error`);

        await contains(`${SIDE_PANEL} input[name=url]`).edit("", { confirm: false });
        await waitForNone(`${SIDE_PANEL} .o_we_url_error`);

        await contains(`${SIDE_PANEL} input[name=url]`).edit(
            "https://www.myvideos.com/video/123456789",
            { confirm: false }
        );
        await waitFor(`${SIDE_PANEL} .o_we_url_warning`);
        expect(`${SIDE_PANEL} .o_we_url_warning`).toHaveAttribute(
            "title",
            /does not seem to be a video of a supported platform/
        );

        await contains(`${SIDE_PANEL} input[name=url]`).edit(
            "https://www.youtube.com/watch?v=qAgW3oG7Zmc",
            { confirm: false }
        );
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await waitFor(videoCard("YouTube - qAgW3oG7Zmc"));
        expect(VIDEO_CARD).toHaveCount(3);
    });

    for (const [platform, provider] of Object.entries(PLATFORMS)) {
        test(`import and insert a ${provider.name} video`, async () => {
            const url = provider.exampleUrls.base;
            await insertVideoLink(url);
            await waitFor(`${EMBEDDED_VIDEO} iframe`);
            expect(getEmbeddedVideoProps()).toMatchObject({ platform, baseUrl: url });
            const [attachment] = MockServer.env["ir.attachment"].search_read(
                [["url", "=", url]],
                ["mimetype", "res_model", "res_id"]
            );
            expect(attachment).toMatchObject({
                mimetype: `video/x-${platform.toLowerCase()}`,
                res_model: "res.partner",
                res_id: EDITED_PARTNER_ID,
            });
        });
    }

    test("import and insert a YouTube playlist, then edit its options", async () => {
        await insertVideoLink(YOUTUBE_PLAYLIST_URL);
        await waitFor(`${EMBEDDED_VIDEO} iframe`);
        expect(`${EMBEDDED_VIDEO} iframe`).toHaveAttribute(
            "data-src",
            "https://www.youtube.com/embed/videoseries?enablejsapi=1&list=playlistId&rel=0"
        );

        await openEmbeddedVideoMenu();
        await contains(".video-edit-options-button").click();
        await waitFor(DIALOG);
        await toggleOption("hideControls");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Save)`).click();
        await waitForNone(".modal");
        expect(getEmbeddedVideoProps()).toMatchObject({
            videoId: "",
            params: { list: "playlistId", hideControls: true },
        });
    });

    // An option a platform does not support is not offered for it. "Vertical"
    // is handled by Odoo, so every platform supports it.
    const playerOptions = ["autoplay", "loop", "hideControls", "hideFullscreen"];
    const optionsByPlatform = {
        youtube: [...playerOptions, "isVertical", "startFrom"],
        instagram: ["isVertical"],
        facebook: ["autoplay", "hideFullscreen", "isVertical", "startFrom"],
        gDrive: ["isVertical"],
        dailymotion: ["isVertical", "startFrom"],
        vimeo: [...playerOptions, "isVertical", "startFrom"],
        twitch: ["autoplay", "isVertical", "startFrom"],
        loom: ["autoplay", "hideControls", "isVertical", "startFrom"],
    };
    for (const [platform, provider] of Object.entries(PLATFORMS)) {
        test(`only the options supported by ${provider.name} are offered`, async () => {
            mockAddUrlRoute();
            const { editor } = await openPartnerForm();
            await openMediaManagerFromPowerbox(editor);
            await chooseVideoCard(await importVideoLink(provider.exampleUrls.base));
            expect(queryAll(`${DIALOG} [data-option]`).map((el) => el.dataset.option)).toEqual(
                optionsByPlatform[platform]
            );
        });
    }

    describe("in an editor without the embedded components", () => {
        for (const [platform, provider] of Object.entries(PLATFORMS)) {
            test(`import and insert a ${provider.name} video`, async () => {
                await insertVideoLink(provider.exampleUrls.base, {
                    arch: NO_EMBEDDED_COMPONENTS_ARCH,
                });
                const videoEl = await waitFor(`${NOTES} .media_iframe_video`);
                expect(videoEl.dataset.platform).toBe(platform);
                expect(`${NOTES} .media_iframe_video iframe`).toHaveAttribute(
                    "src",
                    videoEl.dataset.embedUrl
                );
            });
        }

        test("the player of an inserted video has a title", async () => {
            await insertVideoLink(YOUTUBE_PLAYLIST_URL, { arch: NO_EMBEDDED_COMPONENTS_ARCH });
            const iframe = `${NOTES} .media_iframe_video iframe`;
            await waitFor(iframe);
            expect(iframe).toHaveAttribute("title", "Video player");
            expect(iframe).toHaveAttribute(
                "src",
                "https://www.youtube.com/embed/videoseries?enablejsapi=1&list=playlistId&rel=0"
            );
        });

        test("insert a YouTube video", async () => {
            await insertVideoLink("https://www.youtube.com/watch?v=qAgW3oG7Zmc", {
                arch: NO_EMBEDDED_COMPONENTS_ARCH,
            });
            const videoEl = await waitFor(`${NOTES} .media_iframe_video`);
            expect(EMBEDDED_VIDEO).toHaveCount(0);
            const embedUrl = "https://www.youtube.com/embed/qAgW3oG7Zmc?enablejsapi=1&rel=0";
            expect({ ...videoEl.dataset }).toEqual({
                platform: "youtube",
                baseUrl: "https://www.youtube.com/watch?v=qAgW3oG7Zmc",
                embedUrl,
                videoId: "qAgW3oG7Zmc",
            });
            expect(`${NOTES} .media_iframe_video iframe`).toHaveAttribute("src", embedUrl);
        });

        test("an Instagram video is vertical", async () => {
            await insertVideoLink("https://www.instagram.com/reel/B6dXGTxggTG/", {
                arch: NO_EMBEDDED_COMPONENTS_ARCH,
            });
            const videoEl = await waitFor(`${NOTES} .media_iframe_video`);
            expect({ ...videoEl.dataset }).toEqual({
                platform: "instagram",
                baseUrl: "https://www.instagram.com/reel/B6dXGTxggTG/",
                embedUrl: "https://www.instagram.com/p/B6dXGTxggTG/embed/",
                videoId: "B6dXGTxggTG",
                isVertical: "true",
            });
            expect(`${NOTES} .media_iframe_video iframe`).toHaveAttribute(
                "src",
                "https://www.instagram.com/p/B6dXGTxggTG/embed/"
            );
        });
    });
});

/** Open the menu of the embedded video of the notes. */
async function openEmbeddedVideoMenu() {
    await waitFor(`${EMBEDDED_VIDEO} iframe`);
    await hover(EMBEDDED_VIDEO);
    await contains("button.video-options-button").click();
}

describe("embedded video menu", () => {
    test.tags("mobile");
    test("the menu is displayed over the video on mobile", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_EMBEDDED_VIDEO_ID });
        await waitFor(`${EMBEDDED_VIDEO} iframe`);
        expect(`${EMBEDDED_VIDEO} .video-options-button`).toHaveCount(1);
        await contains(`${EMBEDDED_VIDEO} .video-options-button`).click();
        expect(queryAllTexts(".o-dropdown-item")).toEqual([
            "Replace",
            "Edit video options",
            "Remove",
        ]);
        await contains(".video-edit-options-button").click();
        await waitFor(DIALOG);
    });

    test.tags("desktop");
    test("edit the video options", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_EMBEDDED_VIDEO_ID });
        await openEmbeddedVideoMenu();
        await contains(".video-edit-options-button").click();
        await waitFor(DIALOG);
        expect(".media-manager-kanban-view").toHaveCount(0);
        // the current options
        expect(`${option("autoplay")} input[type=checkbox]`).toBeChecked();
        expect(`${option("loop")} input[type=checkbox]`).not.toBeChecked();

        await toggleOption("autoplay");
        await toggleOption("loop");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Save)`).click();
        await waitForNone(".modal");
        expect(EMBEDDED_VIDEO).toHaveCount(1);
        expect(getEmbeddedVideoProps().params).toMatchObject({ autoplay: false, loop: true });
    });

    test.tags("desktop");
    test("replace the video by another one of the media manager", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_EMBEDDED_VIDEO_ID });
        await openEmbeddedVideoMenu();
        await contains(".video-replace-button").click();
        await waitForMediaManager();
        // only the videos, a single one is chosen
        expect(getCardNames()).toEqual([]);
        expect(VIDEO_CARD).toHaveCount(2);
        expect(".modal .o_select_button").toHaveCount(0);
        // only video links can be imported
        expect(".modal .media-manager-side-panel button:contains(Upload)").toHaveCount(0);
        expect(".modal .btn-import-url").toHaveCount(0);
        expect(".modal .btn-import-video-url").toHaveCount(1);

        await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
        await waitFor(DIALOG);
        await contains(`${DIALOG} .modal-footer .btn-primary`).click();
        await waitForNone(".modal");
        // the new video, with the options of its url (no autoplay)
        expect(EMBEDDED_VIDEO).toHaveCount(1);
        expect(getEmbeddedVideoProps()).toMatchObject({
            videoId: "dQw4w9WgXcQ",
            params: { autoplay: false },
        });
    });
});

describe("replace an embedded video", () => {
    describe.current.tags("desktop");

    test("discarding the options of the new video keeps the replaced one", async () => {
        await openPartnerForm({ resId: PARTNER_WITH_EMBEDDED_VIDEO_ID });
        await openEmbeddedVideoMenu();
        await contains(".video-replace-button").click();
        await waitForMediaManager();
        await contains(`${videoCard("Loom - 1234abcd")} .o_kanban_image`).click();
        await waitFor(`${DIALOG} .modal-title:contains(Loom)`);
        await contains(`${DIALOG} .modal-footer .btn-secondary:contains(Discard)`).click();
        await waitForNone(".modal");
        expect(EMBEDDED_VIDEO).toHaveCount(1);
        expect(getEmbeddedVideoProps()).toMatchObject({
            platform: "youtube",
            params: { autoplay: true },
        });
    });
});

describe("video of an editor without the embedded components", () => {
    describe.current.tags("desktop");

    test("edit its options", async () => {
        const { editor } = await openPartnerForm({ resId: PARTNER_WITH_VIDEO_ID });
        // e.g. from an option of the website builder
        editor.shared.video.editVideoElement(queryOne(`${NOTES} .media_iframe_video`));
        await waitFor(DIALOG);
        // the options are read from the video
        expect(`${option("loop")} input[type=checkbox]`).toBeChecked();

        await toggleOption("autoplay");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Save)`).click();
        await waitForNone(".modal");
        // replaced by the video of the editor (here, an embedded one)
        expect(`${NOTES} .media_iframe_video`).toHaveCount(0);
        expect(getEmbeddedVideoProps().params).toMatchObject({ autoplay: true, loop: true });
    });

    test("replace it from the media manager", async () => {
        const { editor } = await openPartnerForm({ resId: PARTNER_WITH_VIDEO_ID });
        // e.g. the website builder, when double-clicking a video
        editor.shared.media.openMediaDialog({
            node: queryOne(`${NOTES} .media_iframe_video iframe`),
        });
        await waitForMediaManager();
        expect(getCardNames()).toEqual([]);
        expect(VIDEO_CARD).toHaveCount(2);

        await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
        await waitFor(DIALOG);
        await contains(`${DIALOG} .modal-footer .btn-primary`).click();
        await waitForNone(".modal");
        expect(`${NOTES} .media_iframe_video`).toHaveCount(0);
        expect(getEmbeddedVideoProps().params).toMatchObject({ loop: false });
    });
});

describe("video files", () => {
    describe.current.tags("desktop");

    const VIDEO_FILE_URL = "https://example.com/video/my-video.mp4";
    const EDITABLE = ".odoo-editor-editable";
    const PREVIEW = `${DIALOG} .o_video_options_preview video`;
    const VIDEO_FILE_CARD = `${CARD}:has(.o_image[title='my-video.mp4'])`;
    /** @param {boolean} allowVideoFile */
    const getConfig = (allowVideoFile) => ({
        // the videos of an editor without the embedded components
        includePlugins: NO_EMBEDDED_COMPONENTS_FALLBACK_PLUGINS,
        allowVideoFile,
    });
    /** the urls checked as video files */
    let probedUrls;

    beforeEach(() => {
        probedUrls = new Set();
        // A video file url is accepted once its metadata loaded, which no
        // test environment can carry out for real.
        patchWithCleanup(VideoFile, {
            isValidVideoUrl(url) {
                probedUrls.add(url);
                return Promise.resolve(url.endsWith(".mp4") && [url]);
            },
        });
        // as the server: the mimetype of a video file is that of its url
        onRpc("/html_editor/attachment/add_url", async (request) => {
            const { params } = await request.json();
            const id = MockServer.env["ir.attachment"].create({
                name: params.url.split("/").pop(),
                mimetype: "video/mp4",
                type: "url",
                url: params.url,
                local_url: params.url,
                public: true,
            });
            return MockServer.env["ir.attachment"].read([id], ["name", "mimetype", "url"])[0];
        });
    });

    /**
     * Open the media manager in an editor, without the embedded components.
     *
     * @param {Object} [params]
     * @param {boolean} [params.allowVideoFile=true]
     * @param {Object[]} [params.attachments] created before opening it
     */
    async function openMediaManager({ allowVideoFile = true, attachments = [] } = {}) {
        const { editor } = await setupEditor("<p>ab[]cd</p>", {
            config: getConfig(allowVideoFile),
        });
        for (const values of attachments) {
            MockServer.env["ir.attachment"].create(values);
        }
        await insertText(editor, "/media");
        await expectElementCount(".o-we-powerbox", 1);
        await press("Enter");
        await waitForMediaManager();
        return editor;
    }

    /** In the opened media manager, import the url of a video file and choose it. */
    async function chooseVideoFile() {
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(VIDEO_FILE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_success`);
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${VIDEO_FILE_CARD} .o_kanban_image`).click();
        await contains(".modal .o_select_button:enabled").click();
        await waitFor(DIALOG);
        expect([...probedUrls]).toEqual([VIDEO_FILE_URL]);
    }

    async function insert() {
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Insert)`).click();
        await waitForNone(".modal");
    }

    test("insert a video file with the default options", async () => {
        await openMediaManager();
        await chooseVideoFile();
        expect(PREVIEW).toHaveAttribute("src", VIDEO_FILE_URL);
        await insert();

        const containerEl = await waitFor(`${EDITABLE} div.media_iframe_video`);
        const videoEl = queryOne(`${EDITABLE} div.media_iframe_video video`);
        expect(`${EDITABLE} div.media_iframe_video iframe`).toHaveCount(0);
        expect(containerEl.dataset.platform).toBe("video_file");
        // the container holds what the `<video>` element is rebuilt from
        expect(containerEl.dataset.baseUrl).toBe(VIDEO_FILE_URL);
        expect(containerEl.dataset.embedUrl).toBe(VIDEO_FILE_URL);
        expect(videoEl).toHaveAttribute("src", VIDEO_FILE_URL);
        expect(videoEl).toHaveAttribute("controls");
        expect(videoEl).not.toHaveAttribute("loop");
        expect(videoEl).not.toHaveAttribute("autoplay");
    });

    test("insert a video file with the chosen options", async () => {
        await openMediaManager();
        await chooseVideoFile();
        // the fullscreen button of a native player cannot be hidden
        expect(queryAll(`${DIALOG} [data-option]`).map((el) => el.dataset.option)).toEqual([
            "autoplay",
            "loop",
            "hideControls",
            "isVertical",
            "startFrom",
        ]);
        await toggleOption("loop");
        await toggleOption("autoplay");
        await toggleOption("hideControls");
        await insert();

        const videoEl = await waitFor(`${EDITABLE} div.media_iframe_video video`);
        expect(videoEl).toHaveAttribute("loop");
        expect(videoEl).toHaveAttribute("autoplay");
        expect(videoEl).toHaveAttribute("muted");
        // the attribute is not enough on an element not created by the parser
        expect(videoEl.muted).toBe(true);
        expect(videoEl).not.toHaveAttribute("controls");
        // stored on the container as well, the `<video>` is rebuilt from it
        const containerEl = queryOne(`${EDITABLE} div.media_iframe_video`);
        expect(JSON.parse(containerEl.dataset.videoOptions)).toMatchObject({
            loop: true,
            autoplay: true,
            hideControls: true,
        });
    });

    test("the preview of a video file plays when autoplay is enabled", async () => {
        patchWithCleanup(HTMLMediaElement.prototype, {
            play() {
                expect.step("play");
                return Promise.resolve();
            },
            pause() {
                expect.step("pause");
            },
        });
        await openMediaManager();
        await chooseVideoFile();
        const videoEl = queryOne(PREVIEW);
        expect(videoEl.muted).toBe(false);
        expect.verifySteps(["pause"]);

        await toggleOption("autoplay");
        await waitUntil(() => videoEl.muted);
        expect.verifySteps(["play"]);

        await toggleOption("autoplay");
        await waitUntil(() => !videoEl.muted);
        expect.verifySteps(["pause"]);

        // closing the dialog pauses the preview to abort its download
        await contains(`${DIALOG} .modal-footer .btn-secondary`).click();
        await waitForNone(DIALOG);
        expect.verifySteps(["pause"]);
    });

    test("an url that is not a video is not imported", async () => {
        await openMediaManager();
        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(
            "https://www.myvideos.com/page/123456789",
            { confirm: false }
        );
        await waitFor(`${SIDE_PANEL} .o_we_url_warning`);
        expect(`${SIDE_PANEL} .o_we_url_warning`).toHaveAttribute(
            "title",
            /does not seem to be a video file or a video of a supported platform/
        );
        expect([...probedUrls]).toEqual(["https://www.myvideos.com/page/123456789"]);
    });

    test("the video files are only imported as videos when allowed", async () => {
        await openMediaManager({
            allowVideoFile: false,
            attachments: [
                {
                    name: "my-video.mp4",
                    mimetype: "video/mp4",
                    type: "url",
                    url: VIDEO_FILE_URL,
                    local_url: VIDEO_FILE_URL,
                    public: true,
                },
            ],
        });
        expect(VIDEO_FILE_CARD).toHaveCount(1, { message: "as a document" });
        expect(VIDEO_CARD).toHaveCount(2);

        await contains(`${SIDE_PANEL} .btn-import-video-url`).click();
        await contains(`${SIDE_PANEL} input[name=url]`).edit(VIDEO_FILE_URL, { confirm: false });
        await waitFor(`${SIDE_PANEL} .o_we_url_warning`);
        expect(`${SIDE_PANEL} .o_we_url_warning`).toHaveAttribute(
            "title",
            /does not seem to be a video of a supported platform/
        );
        // not even checked
        expect([...probedUrls]).toEqual([]);
    });

    test("edit the options of a video file, read from its element", async () => {
        // no `controls` attribute: the "Hide player controls" option is on
        const { editor } = await setupEditor(
            `<p>ab</p>
            <div class="media_iframe_video" data-platform="video_file">
                <div class="css_editable_mode_display"></div>
                <div class="media_iframe_video_size"></div>
                <video src="${VIDEO_FILE_URL}" playsinline="" contenteditable="false" loop=""></video>
            </div>`,
            { config: getConfig(true) }
        );
        editor.shared.video.editVideoElement(queryOne(`${EDITABLE} .media_iframe_video`));
        await waitFor(DIALOG);
        expect(`${option("loop")} input[type=checkbox]`).toBeChecked();
        expect(`${option("hideControls")} input[type=checkbox]`).toBeChecked();
        expect(PREVIEW).toHaveAttribute("src", VIDEO_FILE_URL);

        await toggleOption("loop");
        await contains(`${DIALOG} .modal-footer .btn-primary:contains(Save)`).click();
        await waitForNone(".modal");
        const videoEl = queryOne(`${EDITABLE} .media_iframe_video video`);
        expect(videoEl).not.toHaveAttribute("loop");
        expect(videoEl).not.toHaveAttribute("controls");
        expect(videoEl).toHaveAttribute("src", VIDEO_FILE_URL);
    });
});
