import { Domain } from "@web/core/domain";
import { animationFrame, before, click, press, queryOne, tick, waitFor } from "@odoo/hoot";
import { unmockedOrm } from "@web/../tests/_framework/module_set.hoot";
import {
    defineModels,
    fields,
    models,
    mountView,
    patchWithCleanup,
    serverState,
    webModels,
} from "@web/../tests/web_test_helpers";
import { HtmlField } from "@html_editor/fields/html_field";
import { setSelection } from "../_helpers/selection";
import { expectElementCount } from "../_helpers/ui_expectations";
import { insertText } from "../_helpers/user_actions";

/**
 * The tests use the product as the end user does: a form view with an html
 * field, the media manager opened from the editor, the real views of the media
 * manager and the fields of the real models. Only the data and the server
 * routes are mocked.
 */

// 1x1 png, loadable by `loadImage` when an image is inserted in the editor.
export const PNG_DATA_URL =
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";

export const YOUTUBE_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";
const YOUTUBE_LOOP_EMBED_URL =
    "https://www.youtube.com/embed/dQw4w9WgXcQ?loop=1&playlist=dQw4w9WgXcQ";

export const EDITED_PARTNER_ID = 101;
export const OTHER_PARTNER_ID = 102;
/** A partner whose notes contain an image. */
export const PARTNER_WITH_IMAGE_ID = 103;
/** A partner whose notes contain an embedded video (autoplay). */
export const PARTNER_WITH_EMBEDDED_VIDEO_ID = 104;
/** A partner whose notes contain a video of an editor without the embedded components (loop). */
export const PARTNER_WITH_VIDEO_ID = 105;

// -----------------------------------------------------------------------------
// Views: the real ones, as defined by html_editor
// -----------------------------------------------------------------------------

const VIEW_REFS = {
    kanban: "html_editor.mediamanager_media_kanban",
    search: "html_editor.mediamanager_media_search",
};

const archsPromises = {};
const archs = { own: {}, combined: {} };

/**
 * Fetch the archs of the media manager views from the server.
 *
 * @param {"own"|"combined"} mode "own": the views as defined by html_editor,
 *  "combined": with the extensions of the installed modules (e.g. ai)
 */
function fetchMediaManagerArchs(mode) {
    archsPromises[mode] ||= (async () => {
        for (const [viewType, ref] of Object.entries(VIEW_REFS)) {
            const [module, name] = ref.split(".");
            const [{ res_id }] = await unmockedOrm(
                "ir.model.data",
                "search_read",
                [
                    [
                        ["module", "=", module],
                        ["name", "=", name],
                    ],
                    ["res_id"],
                ],
                {}
            );
            archs[mode][viewType] =
                mode === "own"
                    ? (await unmockedOrm("ir.ui.view", "read", [[res_id], ["arch_db"]], {}))[0]
                          .arch_db
                    : await unmockedOrm("ir.ui.view", "get_combined_arch", [[res_id]], {});
        }
    })();
    return archsPromises[mode];
}

/**
 * The views of `ir.attachment` requested by the media manager dialog.
 *
 * @param {Object} [params]
 * @param {boolean} [params.withExtensions] include the extensions of the
 *  installed modules (only when their assets are loaded, see
 *  `defineMediaManagerViews`)
 */
export function getMediaManagerViews({ withExtensions = false } = {}) {
    const views = archs[withExtensions ? "combined" : "own"];
    return {
        [`kanban,${VIEW_REFS.kanban}`]: views.kanban,
        [`search,${VIEW_REFS.search}`]: views.search,
    };
}

// -----------------------------------------------------------------------------
// Data
// -----------------------------------------------------------------------------

export const TAGS = { banner: 1, logo: 2 };

export class MediaTag extends models.ServerModel {
    _name = "html_editor.media.tag";

    // the server gives a random color to the new tags (a tag without color is
    // hidden on the cards), the mock server does not run python defaults
    color = fields.Integer({ default: 4 });

    _records = [
        { id: TAGS.banner, name: "Banner", color: 1 },
        { id: TAGS.logo, name: "Logo", color: 2 },
    ];
}

export class ResPartner extends webModels.ResPartner {
    _records = [
        // the partners of the default company and users
        ...serverState.companies.map(({ id, name }) => ({ id, name })),
        { id: serverState.partnerId, name: serverState.partnerName },
        { id: serverState.publicPartnerId, name: serverState.publicPartnerName, active: false },
        { id: serverState.odoobotId, name: "OdooBot", active: false },
        { id: EDITED_PARTNER_ID, name: "Edited partner", comment: "<p>Some notes</p>" },
        { id: OTHER_PARTNER_ID, name: "Other partner", comment: "<p>Other notes</p>" },
        {
            id: PARTNER_WITH_IMAGE_ID,
            name: "Partner with an image",
            comment: `<p><img class="img-fluid" src="${PNG_DATA_URL}" alt="old"></p>`,
        },
        {
            id: PARTNER_WITH_EMBEDDED_VIDEO_ID,
            name: "Partner with an embedded video",
            comment: `<p>Notes</p><div data-embedded="video" data-oe-protected="true" contenteditable="false" data-embedded-props='{"baseUrl":"${YOUTUBE_URL}","videoId":"dQw4w9WgXcQ","platform":"youtube","params":{"startFrom":0,"autoplay":true,"muted":true,"loop":false,"hideControls":false,"hideFullscreen":false,"noCookie":false,"enableJsApi":true,"showRelatedVideos":false}}'></div><p>End</p>`,
        },
        {
            id: PARTNER_WITH_VIDEO_ID,
            name: "Partner with a video",
            comment: `<p>Notes</p><div class="media_iframe_video" data-platform="youtube" data-base-url="${YOUTUBE_URL}" data-embed-url="${YOUTUBE_LOOP_EMBED_URL}" data-video-id="dQw4w9WgXcQ"><div class="css_editable_mode_display"></div><div class="media_iframe_video_size" contenteditable="false"></div><iframe frameborder="0" contenteditable="false" allowfullscreen="allowfullscreen" src="${YOUTUBE_LOOP_EMBED_URL}"></iframe></div><p>End</p>`,
        },
    ];
}

export const LOOM_URL = "https://www.loom.com/share/1234abcd";

/**
 * The attachments of the database: the media manager of the edited partner
 * only shows the first four images (see PARTNER_IMAGES), the videos and the
 * documents (see PARTNER_DOCUMENTS).
 */
export function getAttachmentRecords() {
    return [
        image(1, "banner.png", {
            public: true,
            media_tag_ids: [TAGS.banner],
            create_date: "2026-11-02 10:00:00",
        }),
        image(2, "logo.png", { public: true, is_favorite: true }),
        image(3, "partner.jpg", {
            mimetype: "image/jpeg",
            res_model: "res.partner",
            res_id: EDITED_PARTNER_ID,
            create_uid: serverState.odoobotUid,
        }),
        // an image added by url
        image(10, "link.png", { public: true, type: "url", url: "https://example.com/link.png" }),
        // the videos of the platforms, only listed when inserting media (see VIDEO_CARD)
        image(11, "YouTube - dQw4w9WgXcQ", {
            public: true,
            type: "url",
            mimetype: "video/x-youtube",
            url: YOUTUBE_URL,
            local_url: YOUTUBE_URL,
        }),
        // a platform without thumbnail
        image(12, "Loom - 1234abcd", {
            public: true,
            type: "url",
            mimetype: "video/x-loom",
            url: LOOM_URL,
            local_url: LOOM_URL,
        }),
        // the documents: any other file
        file(5, "document.pdf", { public: true, mimetype: "application/pdf" }),
        file(13, "contract.txt", {
            mimetype: "text/plain",
            res_model: "res.partner",
            res_id: EDITED_PARTNER_ID,
        }),
        // Not displayed: images of another record, technical images
        image(4, "other_partner.png", { res_model: "res.partner", res_id: OTHER_PARTNER_ID }),
        image(6, "banner.png.crop", { public: true }),
        image(7, "logo.webp", {
            public: true,
            mimetype: "image/webp",
            original_id: 2,
            is_favorite: true,
        }),
        image(8, "static.png", { public: true, url: "/web/static/img/logo.png" }),
        image(9, "shape.svg", {
            public: true,
            mimetype: "image/svg+xml",
            url: "/html_editor/shape/brushes/01.svg",
        }),
    ];
}

/** Names of the images shown to the edited partner, in the default order. */
export const PARTNER_IMAGES = ["banner.png", "logo.png", "partner.jpg", "link.png"];

/** Names of the documents shown to the edited partner, in the default order. */
export const PARTNER_DOCUMENTS = ["document.pdf", "contract.txt"];

function file(id, name, values = {}) {
    return image(id, name, {
        local_url: `/web/image/${id}`,
        image_src: false,
        checksum: `checksum_${id}`,
        ...values,
    });
}

function image(id, name, values = {}) {
    return {
        id,
        name,
        mimetype: "image/png",
        type: "binary",
        public: false,
        local_url: PNG_DATA_URL,
        image_src: PNG_DATA_URL,
        create_uid: serverState.userId,
        create_date: "2026-11-16 10:00:00",
        ...values,
    };
}

export class IrAttachment extends webModels.IrAttachment {
    // fresh copies: the mock server updates its records in place
    _records = getAttachmentRecords();
    _views = getMediaManagerViews();

    generate_access_token(ids) {
        return [ids].flat().map((id) => `token_${id}`);
    }
}

/**
 * Whether the domain matches an ir.attachment, by default a public binary png
 * not linked to any record.
 */
export function matchesAttachment(domain, values = {}) {
    return new Domain(domain).contains({
        name: "image.png",
        mimetype: "image/png",
        type: "binary",
        url: false,
        public: true,
        res_model: false,
        res_id: 0,
        original_id: false,
        res_field: false,
        key: false,
        create_uid: 999,
        ...values,
    });
}

/**
 * Define the models and views used by the media manager. The other modules
 * (e.g. website) can define their own `ir.attachment` with the records and
 * views of the helpers.
 */
export function defineMediaManagerModels() {
    before(() => fetchMediaManagerArchs("own"));
    defineModels({ ...webModels, IrAttachment, MediaTag, ResPartner });
}

/** @param {{ withExtensions?: boolean }} [params] see `getMediaManagerViews` */
export function defineMediaManagerViews({ withExtensions = false } = {}) {
    before(() => fetchMediaManagerArchs(withExtensions ? "combined" : "own"));
}

// -----------------------------------------------------------------------------
// User interactions
// -----------------------------------------------------------------------------

export const PARTNER_FORM_ARCH = /* xml */ `
    <form>
        <field name="name"/>
        <field name="comment" widget="html"/>
    </form>`;

/**
 * Open the form of a partner, with its notes in an html field.
 *
 * @param {Object} [params]
 * @param {number|false} [params.resId] false for a new partner
 * @param {number[]} [params.resIds] the records of the pager
 * @param {string} [params.arch] e.g. to give options to the html field
 * @returns {Promise<{ editor: import("@html_editor/editor").Editor }>} the
 *  editor of the displayed record (updated when another record is displayed)
 */
export async function openPartnerForm({
    resId = EDITED_PARTNER_ID,
    resIds,
    arch = PARTNER_FORM_ARCH,
} = {}) {
    const result = captureHtmlFieldEditor();
    await mountView({
        type: "form",
        resModel: "res.partner",
        resId: resId || undefined,
        resIds,
        arch,
    });
    return result;
}

/**
 * @returns {{ editor: import("@html_editor/editor").Editor }} the editor of the
 *  last loaded html field
 */
export function captureHtmlFieldEditor() {
    const result = {};
    patchWithCleanup(HtmlField.prototype, {
        onEditorLoad(editor) {
            result.editor = editor;
            return super.onEditorLoad(...arguments);
        },
    });
    return result;
}

export async function waitForMediaManager() {
    await waitFor(".modal .media-manager-kanban-view");
    await animationFrame();
}

/**
 * In the notes of the opened partner, insert media with the "/media" command
 * of the powerbox.
 */
export async function openMediaManagerFromPowerbox(editor) {
    const editable = queryOne("[name='comment'] .odoo-editor-editable");
    await click(editable);
    // the notes of a new record are empty
    setSelection({ anchorNode: editable.querySelector("p") || editable, anchorOffset: 0 });
    await insertText(editor, "/media");
    await expectElementCount(".o-we-powerbox", 1);
    await press("Enter");
    await waitForMediaManager();
}

/** Replace an image of the notes from the toolbar. */
export async function openMediaManagerFromImageToolbar(imageSelector = "img") {
    await click(`[name='comment'] .odoo-editor-editable ${imageSelector}`);
    await tick(); // selectionchange
    await waitFor(".o-we-toolbar");
    await click(".o-we-toolbar button[name='replace_image']");
    await waitForMediaManager();
}

export const CARD = ".modal .o_kanban_record:not(.o_kanban_ghost)";

/** @param {string} name */
export function card(name) {
    return `${CARD}:has(img[alt='${name}'])`;
}

/** The cards of the videos (see getAttachmentRecords). */
export const VIDEO_CARD = `${CARD}:has(.o_video_thumbnail)`;

/** @param {string} name */
export function videoCard(name) {
    return `${VIDEO_CARD}:has([title='${name}'])`;
}

/** Names of the displayed images (not the videos), from the alt of their thumbnail. */
export function getCardNames() {
    return [
        ...document.querySelectorAll(`${CARD} .o_kanban_image img:not(.o_video_thumbnail img)`),
    ].map((img) => img.alt);
}

/** The cards of the documents, with the icon of their type. */
export const DOCUMENT_CARD = `${CARD}:has(.o_image_thumbnail)`;

/** @param {string} name */
export function documentCard(name) {
    return `${DOCUMENT_CARD}:has([title='${name}'])`;
}

/** Names of the displayed documents. */
export function getDocumentNames() {
    return [...document.querySelectorAll(`${CARD} .o_image_thumbnail`)].map((el) => el.title);
}
