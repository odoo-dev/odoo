import { describe, expect, test } from "@odoo/hoot";
import { click, queryAll, waitFor } from "@odoo/hoot-dom";
import {
    contains,
    defineModels,
    editSearch,
    getMockEnv,
    makeTestApp,
    models,
    mountWithCleanup,
    onRpc,
    validateSearch,
} from "@web/../tests/web_test_helpers";
import { CustomMediaDialog } from "@html_editor/fields/x2many_field/custom_media_dialog";
import {
    defineMediaManagerModels,
    openMediaManagerFromPowerbox,
    openPartnerForm,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";

const UNSPLASH_CARD = ".modal .o_media_manager_external_card[data-source='unsplash']";

describe("media manager", () => {
    defineMediaManagerModels();

    test("Unsplash photos are listed for a searched text, and inserted", async () => {
        onRpc("/html_editor/media_library_search", () => ({ media: [], results: 0 }));
        onRpc("/web_unsplash/fetch_images", async (request) => {
            const { params } = await request.json();
            expect.step(`fetch_images ${params.query}`);
            return {
                total: 1,
                total_pages: 1,
                results: [
                    {
                        id: "oXV3bzR7jxI",
                        alt_description: "An image alt description",
                        urls: { regular: "https://images.unsplash.com/photo-1?w=1080" },
                        user: { name: "Username", links: { html: "https://example.com/" } },
                        links: { download_location: "https://example.com/" },
                    },
                ],
            };
        });
        onRpc("/web_unsplash/attachment/add", async (request) => {
            const { params } = await request.json();
            expect.step(`attachment/add ${params.query} ${params.res_model}`);
            expect(Object.keys(params.unsplashurls)).toEqual(["oXV3bzR7jxI"]);
            return [
                {
                    id: 50,
                    name: "unsplash_oXV3bzR7jxI_cat.png",
                    description: "An image alt description",
                    mimetype: "image/png",
                    url: "/unsplash/oXV3bzR7jxI/cat.png",
                    image_src: "/web/static/img/logo2.png",
                },
            ];
        });
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        expect(UNSPLASH_CARD).toHaveCount(0);

        await editSearch("cat");
        await validateSearch();
        expect.verifySteps(["fetch_images cat"]);
        expect(UNSPLASH_CARD).toHaveCount(1);
        expect(`${UNSPLASH_CARD} .o_media_manager_external_author`).toHaveText("Username");

        await contains(`${UNSPLASH_CARD} img`).click();
        await contains(".modal .o_select_button").click();
        expect.verifySteps(["attachment/add cat res.partner"]);
        await waitFor("[name='comment'] .odoo-editor-editable img");
        expect(queryAll("[name='comment'] .odoo-editor-editable img").map((img) => img.alt)).toEqual(
            ["An image alt description"]
        );
    });

    test("Unsplash error is displayed when there is no key", async () => {
        onRpc("/html_editor/media_library_search", () => ({ media: [], results: 0 }));
        onRpc("/web_unsplash/fetch_images", () => ({ error: "key_not_found" }));
        const { editor } = await openPartnerForm();
        await openMediaManagerFromPowerbox(editor);
        await editSearch("cat");
        await validateSearch();
        await waitFor(".modal .o_media_manager_external_error");
        expect(".modal .o_media_manager_external_error").toHaveText(
            /Setup Unsplash to access royalty free photos/
        );
        // the credentials can be set right there
        expect(".modal .o_media_manager_external_error input").toHaveCount(2);
        expect(UNSPLASH_CARD).toHaveCount(0);
    });
});

test("Unsplash images are processed correctly in CustomMediaDialog", async () => {
    class IrAttachment extends models.Model {
        _name = "ir.attachment";
    }
    defineModels([IrAttachment]);

    const fetchDef = Promise.withResolvers();
    onRpc("/web_unsplash/fetch_images", () => {
        fetchDef.resolve();
        return {
            total: 1,
            total_pages: 1,
            results: [{
                id: "unsplash123",
                urls: { regular: "/web/static/img/logo2.png" },
                user: { name: "Logo", links: { html: "" } },
                links: { download_location: "" },
            }],
        }
    });
    onRpc("/html_editor/media_library_search", () => {
        return { media: [], results: null };
    });
    onRpc("/web_unsplash/attachment/add", async (request) => {
        const { params } = await request.json();
        expect(params.res_model).toBe("product.product");
        return [{ id: 99, mimetype: "image/png", image_src: "/web/static/img/logo2.png" }];
    });
    onRpc("ir.attachment", "search_read", () => []);
    onRpc("ir.attachment", "generate_access_token", () => ["12345"]);

    let savePayload;
    await makeTestApp();
    const env = getMockEnv();
    env.dialogData = { close: () => {}, isActive: true, scrollToOrigin: () => {} },
    await mountWithCleanup(CustomMediaDialog, {
        env,
        props: {
            resModel: "product.product",
            resId: 1,
            close: () => {},
            save: () => {},
            imageSave: (attachments) => { savePayload = attachments; },
            document: document,
        },
    });
    contains("input.o_we_search").edit("Logo");
    await fetchDef.promise;
    await waitFor("img[title='Logo']");
    await click(".o_button_area[aria-label='Logo']");
    await click(".o_select_media_dialog .btn-primary");
    expect(savePayload).toEqual([{ id: 99 }]);
});
