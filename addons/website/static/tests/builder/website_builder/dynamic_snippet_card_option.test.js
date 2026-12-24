import { waitForEndOfOperation } from "@html_builder/../tests/helpers";
import { getIframeInput } from "@html_editor/../tests/_helpers/iframe_input";
import { beforeEach, expect, test } from "@odoo/hoot";
import { animationFrame, queryAll, queryOne, resize, waitFor } from "@odoo/hoot-dom";
import { contains, onRpc } from "@web/../tests/web_test_helpers";
import { defineWebsiteModels, setupWebsiteBuilder } from "../website_helpers";

defineWebsiteModels();

const PANEL = ".o_hb_options_container[data-container-title='Card']";
const UNDO = ".o_hb_snippets_top_actions button[data-icon='undo']";
const REDO = ".o_hb_snippets_top_actions button[data-icon='redo']";
const SHAPE_ID = "html_builder/Connections/01";
const RED = "rgb(255, 0, 0)";
const CARD = `<a href="/event/1" class="s_events_event card h-100"><div class="card-body">Title</div></a>`;
const TEMPLATE_KEY = "website.dynamic_filter_template_test_item";

beforeEach(() => {
    // The editor reads the metadata of the link of a selected card.
    onRpc("/event/1", () => "<html></html>");
    onRpc("/website/snippet/filters", async (args) => {
        const { params } = JSON.parse(new TextDecoder().decode(await args.arrayBuffer()));
        return Array(params.limit).fill(CARD);
    });
    onRpc("/website/snippet/options_filters", () => [
        { id: 1, name: "Events", model_name: "event.event", limit: 16 },
    ]);
    onRpc("/website/snippet/filter_templates", () => [{ key: TEMPLATE_KEY }]);
});

function setup(cardStyle) {
    return setupWebsiteBuilder(
        `<section id="grid" data-snippet="s_dynamic_snippet" data-name="Dynamic Snippet"
                class="s_dynamic_snippet s_dynamic" data-custom-template-data="{}"
                data-filter-id="1" data-number-of-records="3"
                data-template-key="${TEMPLATE_KEY}" data-column-classes="col-12 col-sm-4"
                ${cardStyle ? `data-card-style='${cardStyle}'` : ""}>
            <div class="container">
                <div class="row">
                    <section class="s_dynamic_snippet_content o_not_editable col-12">
                        <div class="dynamic_snippet_template"></div>
                    </section>
                </div>
            </div>
        </section>`,
        {
            loadIframeBundles: true,
            interactions: ["website.dynamic_snippet", "website.dynamic_snippet_card"],
        }
    );
}

const cardEls = () => queryAll(":iframe #grid .dynamic_snippet_template .card");

/** The attribute and the look of the cards, which must all be the same. */
function state() {
    const looks = cardEls().map((cardEl) => ({
        classes: [...cardEl.classList].sort(),
        style: cardEl.getAttribute("style") || "",
        shape: cardEl.querySelector(":scope > .o_we_shape")?.outerHTML || "",
    }));
    expect(looks).toHaveLength(3);
    for (const look of looks) {
        expect(look).toEqual(looks[0], { message: "all cards match" });
    }
    const attribute = queryOne(":iframe #grid").getAttribute("data-card-style");
    return { style: attribute && JSON.parse(attribute), card: looks[0] };
}

async function selectCard() {
    await contains(":iframe #grid .card:first").click();
    await waitFor(PANEL);
}

async function clickAndWait(selector) {
    await contains(selector).click();
    await waitForEndOfOperation();
}

const openColors = () => contains(`${PANEL} [data-label='Background'] .o_we_color_preview`).click();

const shapeItem = (id) =>
    `.o_pager_container [data-action-id='setBackgroundShape'][data-action-value='${id}']`;
const SHAPE_BUTTON = `${PANEL} [data-label='Shape'] button.o_hb_btn:first`;

test.timeout(40000);
test("card style applies to all cards, survives a re-render, undo and save", async () => {
    const views = [];
    onRpc("ir.ui.view", "save", ({ args }) => {
        views.push(args[1]);
        return true;
    });
    await setup();
    const initial = state();
    await selectCard();

    await openColors();
    await contains(".o-overlay-item button.custom-tab").click();
    const inputEl = await getIframeInput(
        ".o_font_color_selector .o_color_picker_inputs iframe.o_hex_iframe",
        "input[name='hex_input']"
    );
    await contains(inputEl).edit("#FF0000");
    await waitForEndOfOperation();
    await openColors(); // Close the picker.
    await waitForEndOfOperation();
    const colored = state();
    expect(colored.style.style["background-color"]).toInclude(RED);
    await clickAndWait(UNDO);
    expect(state()).toEqual(initial);
    expect(queryOne(UNDO).disabled).toBe(true);
    await clickAndWait(REDO);
    expect(state()).toEqual(colored);
    expect(queryOne(REDO).disabled).toBe(true);

    // Render the cards again while a shadow is previewed.
    await contains(`${PANEL} [data-label='Shadow'] .dropdown-toggle`).click();
    await contains(".o_hb_select_dropdown_item:contains('Large')").hover();
    await waitForEndOfOperation();
    const [oldCardEl] = cardEls();
    expect(oldCardEl).toHaveClass("shadow-lg");
    await resize({ width: 500 });
    await animationFrame();
    await waitForEndOfOperation();
    await waitFor(":iframe #grid .dynamic_snippet_template .card:eq(2)");
    expect(cardEls()[0]).not.toBe(oldCardEl, { message: "cards rendered again" });

    // No new click on a card.
    await contains(SHAPE_BUTTON).click();
    await clickAndWait(shapeItem(SHAPE_ID));
    const shaped = state();
    expect(shaped.style.shape.data.shape).toBe(SHAPE_ID);
    expect(shaped.style.style).toEqual(colored.style.style);
    expect(shaped.card.classes).not.toInclude("shadow-lg");

    await clickAndWait(`${PANEL} [data-label='Shape'] button[data-action-id='setBackgroundShape']`);
    await openColors();
    await clickAndWait(".o-overlay-item .o_color_picker_reset");
    expect(state()).toEqual(initial);

    await clickAndWait(UNDO);
    await clickAndWait(UNDO);
    expect(state()).toEqual(shaped);
    await clickAndWait(".o_hb_snippets_top_actions button[data-action='save']");
    expect(views).toHaveLength(1);
    const savedEl = new DOMParser().parseFromString(views[0], "text/html").body;
    const sectionEl = savedEl.querySelector("section[data-snippet]");
    expect(JSON.parse(sectionEl.dataset.cardStyle)).toEqual(shaped.style);
    expect(savedEl.querySelectorAll(".dynamic_snippet_template > *")).toHaveLength(0);
});

test("hovering then picking a shape over a saved one keeps one", async () => {
    const url = "/html_editor/shape/html_builder%2FConnections%2F01.svg?c5=%23FF0000";
    await setup(
        JSON.stringify({
            shape: {
                data: {
                    shape: SHAPE_ID,
                    colors: { c5: "o-color-1" },
                    flip: [],
                    showOnMobile: false,
                    shapeAnimationSpeed: "0",
                },
                class: "o_we_shape o_html_builder_Connections_01",
                style: `background-image: url("${url}");`,
            },
        })
    );
    const otherId = "html_builder/Connections/02";
    const shapeCounts = () =>
        cardEls().map((cardEl) => cardEl.querySelectorAll(":scope > .o_we_shape").length);
    await selectCard();
    expect(shapeCounts()).toEqual([1, 1, 1]);

    await contains(SHAPE_BUTTON).click();
    await contains(shapeItem(otherId)).hover();
    await waitForEndOfOperation();
    expect(shapeCounts()).toEqual([1, 1, 1]);
    // Moving the pointer away ends the preview.
    await contains(":iframe body").hover();
    await waitForEndOfOperation();
    expect(shapeCounts()).toEqual([1, 1, 1]);
    await clickAndWait(shapeItem(otherId));
    expect(shapeCounts()).toEqual([1, 1, 1]);
    expect(state().style.shape.data.shape).toBe(otherId);
    await clickAndWait(UNDO);
    expect(shapeCounts()).toEqual([1, 1, 1]);
    expect(state().style.shape.data.shape).toBe(SHAPE_ID);
    await clickAndWait(REDO);
    expect(shapeCounts()).toEqual([1, 1, 1]);
    expect(state().style.shape.data.shape).toBe(otherId);
});
