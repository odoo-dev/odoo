import { describe, expect, queryFirst, queryOne, test } from "@odoo/hoot";
import {
    defineWebsiteModels,
    setupWebsiteBuilder,
    waitForThemeReveal,
} from "@website/../tests/builder/website_helpers";
import { contains } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineWebsiteModels();

test("fill color preview shows the hover fill color in outline mode", async () => {
    await setupWebsiteBuilder(
        '<p><a href="https://test.com/" class="btn btn-outline-custom" >Link label</a></p>',
        { loadIframeBundles: true }
    );
    await contains(":iframe p > a").click();

    // Set a background color
    await contains("[data-label=Fill] .o_we_color_preview").click();
    await contains(".o_color_button[data-color='#0000FF']").click();

    expect(":iframe p > a").toHaveStyle(
        "background-color: rgba(0, 0, 0, 0); background-image: none",
        {
            message:
                "When not hovering, the button background should be transparent in outline mode",
        }
    );
    expect(":iframe p > a").toHaveStyle("background-color: rgb(0, 0, 255)", { inline: true });
    expect("[data-label=Fill] .o_we_color_preview").toHaveStyle(
        "background-color: rgb(0, 0, 255)",
        { inline: true, message: "The fill color preview should show the hover fill color" }
    );

    // Set a background gradient
    await contains("[data-label=Fill] .o_we_color_preview").click();
    await contains(".gradient-tab").click();
    const gradientButton = queryFirst(".o_gradient_color_button");
    const gradient = gradientButton.dataset.color;
    await contains(gradientButton).click();

    expect(":iframe p > a").toHaveStyle(
        "background-color: rgba(0, 0, 0, 0); background-image: none",
        {
            message:
                "When not hovering, the button background should be transparent in outline mode",
        }
    );
    expect(":iframe p > a").toHaveStyle({ "background-image": gradient }, { inline: true });
    expect("[data-label=Fill] .o_we_color_preview").toHaveStyle(
        { "background-image": gradient },
        { inline: true, message: "The fill color preview should show the hover fill color" }
    );
});

test("keep current style when switching from button", async () => {
    await setupWebsiteBuilder('<p><a href="#" class="btn btn-secondary">Button Secondary</a></p>', {
        loadIframeBundles: true,
    });

    const button = queryOne(":iframe p > a");
    const look = () => {
        const computedStyle = getComputedStyle(button);
        return {
            "background-color": computedStyle.backgroundColor,
            border: computedStyle.border,
            color: computedStyle.color,
        };
    };
    const buttonSecondaryLook = look();
    await contains(":iframe p > a").click();

    expect("[data-label=Type] .o_hb_select_toggle").toHaveText("Button Secondary");
    await contains("[data-label=Type] .o_hb_select_toggle").click();
    await contains(".o_popover .dropdown-item:contains('Custom')").click();

    expect(":iframe p > a").toHaveClass("btn btn-custom");
    expect(look()).toEqual(buttonSecondaryLook);
    // [PROP] The colors are copied inline; a border width equal to bare `.btn`'s is not.
    expect(":iframe p > a").toHaveStyle(
        {
            "background-color": buttonSecondaryLook["background-color"],
            color: buttonSecondaryLook.color,
        },
        { inline: true }
    );
    expect(button.style.borderTopWidth).toBe("");
});

test("pencil icon highlights the targeted button row of the current preset only", async () => {
    await setupWebsiteBuilder(
        `<p>
            <a href="#" class="btn btn-custom test-target">clickme</a>
        </p>`,
        {
            loadIframeBundles: true,
        }
    );

    await contains(":iframe p > a.test-target").click();
    await contains("[data-label='Type'] .o_hb_select_toggle").click();
    await contains(".o_popover a.o_hb_theme_tab_link").click();

    await waitForThemeReveal();
    expect("button[data-name='customize']").not.toHaveClass("active");
    expect("button[data-name='theme']").toHaveClass("active");
    expect(".o_hb_row[data-label='Primary Buttons']").toHaveClass("o_hb_row_highlight");

    await contains(".o_cc_preview_wrapper:has(.o_cc2)").click();
    expect(
        ".o_hb_row:has(.o_cc2) + .o_hb_collapse_content [data-label='Primary Buttons']"
    ).not.toHaveClass("o_hb_row_highlight");
});
