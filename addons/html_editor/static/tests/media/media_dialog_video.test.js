import { describe, expect, mockFetch, test } from "@odoo/hoot";
import { hover } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";

import { setupEditor } from "../_helpers/editor";

import { EMBEDDED_COMPONENT_PLUGINS } from "@html_editor/plugin_sets";
import { MAIN_EMBEDDINGS } from "@html_editor/others/embedded_components/embedding_sets";
import { getContent } from "../_helpers/selection";
import { contains } from "../../../../web/static/tests/_framework/dom_test_helpers";
const EMBEDDED_COMPONENTS_CONFIG = {
    includePlugins: EMBEDDED_COMPONENT_PLUGINS,
    resources: { embedded_components: MAIN_EMBEDDINGS },
};

const getEmbededComponentHtml = (videoId) =>
    `<div data-embedded="video" data-oe-protected="true" contenteditable="false" data-embedded-props='{"baseUrl":"https://www.youtube.com/watch?v=${videoId}","videoId":"${videoId}","platform":"youtube","params":{"startFrom":0,"autoplay":false,"loop":false,"hideControls":false,"hideFullscreen":false,"noCookie":false,"enableJsApi":true,"showRelatedVideos":false}}' class=""><iframe title="Video player" frameborder="0" allowfullscreen="allowfullscreen" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" src="" data-base-url="https://www.youtube.com/watch?v=${videoId}" data-src="https://www.youtube.com/embed/${videoId}?enablejsapi=1&rel=0"> Your browser does not support iframe. </iframe></div>`;

describe("media dialog video", () => {
    describe("with embeded Components", () => {
        test("Should delete an existing video and keep focus", async () => {
            const { el } = await setupEditor(
                `<p>a[]b</p>${getEmbededComponentHtml("dQw4w9WgXcQ")}<p>cd</p>`,
                {
                    config: EMBEDDED_COMPONENTS_CONFIG,
                }
            );
            mockFetch(() => '{"data": "mockFetch api result data"}');
            hover('div[data-embedded="video"]');
            await animationFrame();
            await contains("button.video-options-button").click();
            await contains(".video-delete-button").click();
            await animationFrame();

            expect(getContent(el)).toBe(`<p>a[]b</p><p>cd</p>`);
        });
    });
});
