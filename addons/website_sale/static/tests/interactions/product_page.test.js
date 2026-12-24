import { setupInteractionWhiteList, startInteractions } from "@web/../tests/public/helpers";

import { describe, expect, test } from "@odoo/hoot";
import { queryOne } from "@odoo/hoot-dom";

setupInteractionWhiteList("website_sale.product_page");
describe.current.tags("interaction_dev");

const carousel = (name) => `
    <div id="o-carousel-product" class="carousel slide" data-name="${name}">
        <div class="carousel-inner">
            <div class="carousel-item active"><img class="product_detail_img"></div>
            <div class="carousel-item"><img class="product_detail_img"></div>
        </div>
    </div>`;

async function startProductPage() {
    const { core } = await startInteractions(`
        <div class="o_wsale_product_page">
            <meta property="og:image" content="">
            <div id="product_detail_main" data-image-layout="carousel">
                ${carousel("first")}
            </div>
        </div>
    `);
    return core.interactions[0].interaction;
}

test("the replaced carousel is disposed", async () => {
    const productPage = await startProductPage();
    const mainEl = queryOne("#product_detail_main");
    const firstEl = queryOne("#o-carousel-product");
    window.Carousel.getOrCreateInstance(firstEl);

    productPage._updateProductImages(mainEl, carousel("second"));
    const secondEl = queryOne("#o-carousel-product");
    expect(secondEl).toHaveAttribute("data-name", "second");
    expect(window.Carousel.getInstance(firstEl)).toBe(null);
    expect(window.Carousel.getInstance(secondEl)).not.toBe(null);

    productPage._updateProductImages(mainEl, carousel("third"));
    expect(window.Carousel.getInstance(secondEl)).toBe(null);
});
