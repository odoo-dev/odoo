import { expect, test } from "@odoo/hoot";
import { waitForNone } from "@odoo/hoot-dom";
import {
    contains,
    dataURItoBlob,
    defineModels,
    fields,
    MockServer,
    models,
    onRpc,
} from "@web/../tests/web_test_helpers";
import {
    card,
    PNG_DATA_URL,
    videoCard,
    waitForMediaManager,
} from "@html_editor/../tests/media_manager/media_manager_test_helpers";
import {
    defineWebsiteModels,
    setupWebsiteBuilder,
} from "@website/../tests/builder/website_helpers";

class ProductTag extends models.Model {
    _name = "product.tag";

    name = fields.Char();
}

class ProductProduct extends models.Model {
    _name = "product.product";

    id = fields.Integer();
    name = fields.Char();
    image_1920 = fields.Image();
    product_tag_ids = fields.Many2many({ relation: "product.tag" });
    additional_product_tag_ids = fields.Many2many({ relation: "product.tag" });

    _records = [
        { id: 13, name: "Variant 1", image_1920: "/9j/4AAQSkL6D8wwP//Z" },
        { id: 14, name: "Variant 2", image_1920: null },
    ];
}

class ProductRibbon extends models.Model {
    _name = "product.ribbon";
}

defineWebsiteModels();
defineModels([ProductTag, ProductProduct, ProductRibbon]);

test("Product page options", async () => {
    const { waitSidebarUpdated } = await setupWebsiteBuilder(`
        <main>
            <div class="o_wsale_product_page">
                <section
                    id="product_detail"
                    class="oe_website_sale mt-1 mt-lg-2 mb-5 o_wsale_container_lg container-lg
                        o_wsale_product_page_opt_image_width_66_pc
                        o_wsale_product_page_opt_image_ratio_1_1
                        o_wsale_product_page_opt_image_ratio_mobile_auto
                        o_wsale_product_page_opt_image_radius_none
                        o_wsale_product_page_opt_separators"
                >
                    <div id="product_detail_main" data-image-layout="carousel">
                        <div class="o_wsale_product_images" data-image-amount="2">
                            <div id="o-carousel-product">
                                <div class="carousel-item h-100 text-center active o_colored_level" style="min-height: 693px;">
                                    <div name="o_img_with_max_suggested_width"
                                        class="d-flex align-items-start justify-content-center h-100 oe_unmovable"
                                        data-oe-xpath="/t[1]/div[2]/div[1]" data-oe-model="product.product" data-oe-id="13"
                                        data-oe-field="image_1920" data-oe-type="image"
                                        data-oe-expression="product_image.image_1920" contenteditable="false">
                                        <img class="product_detail_img">
                                    </div>
                                </div>
                                <div class="carousel-item h-100 text-center active o_colored_level" style="min-height: 693px;">
                                    <div name="o_img_with_max_suggested_width"
                                        class="d-flex align-items-start justify-content-center h-100 oe_unmovable"
                                        data-oe-xpath="/t[1]/div[2]/div[1]" data-oe-model="product.product" data-oe-id="14"
                                        data-oe-field="image_1920" data-oe-type="image"
                                        data-oe-expression="product_image.image_1920" contenteditable="false">
                                        <img>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
            </div>
        </main>`);

    onRpc("/website/theme_customize_data", () => expect.step("theme_customize_data"));
    onRpc("/website/theme_customize_data_get", () => expect.step("theme_customize_data_get"));
    onRpc("/shop/config/website", () => expect.step("config"));
    onRpc("ir.ui.view", "save", () => {
        expect.step("save");
        return [];
    });
    onRpc("product.product", "write", () => {
        expect.step("product_write");
        return true;
    });

    const base64Image =
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAgAAAAIAQMAAAD+wSzIAAAABlBMVEX///+/v7+jQ3Y5" +
        "AAAADklEQVQI12P4AIX8EAgALgAD/aNpbtEAAAAASUVORK5CYIIA";
    MockServer.env["ir.attachment"].create({
        name: "hoot.png",
        mimetype: "image/png",
        type: "binary",
        public: true,
        local_url: "/web/image/hoot.png",
        image_src: "/web/image/hoot.png",
    });
    onRpc("/html_editor/get_image_info", () => {
        expect.step("get_image_info");
        return {
            attachment: { id: 1 },
            original: { id: 1, image_src: "/web/image/hoot.png", mimetype: "image/png" },
        };
    });
    onRpc("/html_editor/modify_image/1", async (request) => ({
        image_src: "/web/image/hoot.png",
        access_token: "1234",
        public: false,
    }));
    onRpc("/web/image/hoot.png", () => {
        // converted image won't be used if original is not larger
        return dataURItoBlob(base64Image + "A".repeat(1000));
    });

    await contains(":iframe .product_detail_img", { visible: false }).click();
    await contains("[data-action-id=replaceMedia]").click();
    await waitForMediaManager();
    await contains(`${card("hoot.png")} .o_kanban_image`).click();
    await expect.waitForSteps(["get_image_info"]);
    await waitForNone(".modal");

    expect(":iframe #product_detail_main img[src^='data:image/webp;base64,']").toHaveCount(1);
    expect(":iframe img").toHaveCount(2);
    await contains(":iframe .o_wsale_product_page").click();
    await contains("button#o_wsale_image_width").click();
    // Avoid selecting the first option to prevent the image layout option from disappearing
    await contains("[data-action-id=productPageImageWidth][data-action-value='50_pc']").click();
    await expect.waitForSteps(["theme_customize_data_get", "config"]);
    await waitSidebarUpdated();

    await contains("button#o_wsale_image_layout").click();
    await contains("[data-action-id=productPageImageLayout]").click();
    await waitSidebarUpdated();
    await expect.waitForSteps([
        // Activate the carousel view and change the shop config
        "config",
        // Save the pending image width class changes
        "save",
        // Save the image changes
        "save",
        // Reload the view
        "theme_customize_data_get",
    ]);

    // Make sure that clicking quickly on a builder button after an clicking on
    // an action that reloads the editor does not produce a crash.
    await contains("[data-action-id=websiteConfig].o_we_buy_now_btn").click();
    await contains("button#o_wsale_image_layout").click();
    await expect.waitForSteps(["theme_customize_data", "theme_customize_data_get"]);
});

/** Add media to a product: open the media manager from the options of its page. */
async function openProductMediaManager() {
    onRpc("ir.attachment", "web_create_image_variants", () => []);
    await setupWebsiteBuilder(`
        <main>
            <div class="o_wsale_product_page">
                <section id="product_detail">
                    <h1>Chair</h1>
                    <div id="product_detail_main" data-image-layout="carousel">
                        <div class="js_product js_add_cart_variants"><i data-product-id="13"></i></div>
                    </div>
                </section>
            </div>
        </main>`);
    await contains(":iframe #product_detail h1").click();
    await contains("[data-action-id=productAddImage]").click();
    await waitForMediaManager();
}

test("add an image to the product", async () => {
    onRpc("/shop/product/extra-media", async (request) => {
        const { params } = await request.json();
        expect.step("extra-media");
        expect(params.media).toEqual([{ id: 2 }]);
    });
    await openProductMediaManager();
    await contains(`${card("logo.png")} .o_kanban_image`).click();
    await contains(".modal .o_select_button:enabled").click();
    await expect.waitForSteps(["extra-media"]);
});

test("add images and videos to the product", async () => {
    onRpc("https://img.youtube.com/vi/*", () => dataURItoBlob(PNG_DATA_URL), { pure: true });
    onRpc("/shop/product/extra-media", async (request) => {
        const { params } = await request.json();
        expect.step("extra-media");
        expect(params.product_product_id).toBe("13");
        const [image, video] = params.media;
        expect(params.media).toHaveLength(2);
        expect(image).toEqual({ id: 2 });
        expect(video.name).toBe("YouTube - dQw4w9WgXcQ");
        expect(video.video_url).toMatch(/youtube\.com\/embed\/dQw4w9WgXcQ/);
        expect(video.image_1920).toBe(PNG_DATA_URL.split(",")[1]);
    });
    await openProductMediaManager();
    await contains(`${videoCard("YouTube - dQw4w9WgXcQ")} .o_kanban_image`).click();
    await contains(`${card("logo.png")} .o_kanban_image`).click();
    await contains(".modal .o_select_button:enabled").click();
    await contains(".o_video_options_dialog .modal-footer .btn-primary").click();
    await expect.waitForSteps(["extra-media"]);
});
