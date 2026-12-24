import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";
import {
    applyDynamicSnippetCardStyle,
    DYNAMIC_SNIPPET_CARD_SELECTOR,
    getDynamicSnippetCardStyle,
} from "@website/utils/dynamic_snippets";

const SNIPPET_SELECTOR = "section[data-snippet]";

/**
 * The options edit the card the user clicked. Its style is then stored on the
 * snippet, the only part which is saved, and applied to all its cards.
 */
export class DynamicSnippetCardOptionPlugin extends Plugin {
    static id = "dynamicSnippetCardOption";
    static dependencies = ["domObserver", "backgroundShapeOption"];

    /** @type {import("plugins").WebsiteResources} */
    resources = {
        builder_options_render_context: {
            dynamicSnippetCardSelector: DYNAMIC_SNIPPET_CARD_SELECTOR,
        },
        auto_unfold_container_providers: {
            selector: DYNAMIC_SNIPPET_CARD_SELECTOR,
            target: SNIPPET_SELECTOR,
        },
        // Before the DOM observer collects the mutations of the commit, so that
        // the style is part of it.
        pending_history_commit_data_processors: withSequence(-1, (data) => {
            // An undo, redo or restore already sets the right style.
            if (!data.relatedCommit) {
                this.storeCardStyles();
            }
            return data;
        }),
        on_content_updated_handlers: this.applyCardStyles.bind(this),
        on_savepoint_restored_handlers: () => this.applyCardStyles(this.editable),
        on_website_color_updated_handlers: this.updateShapeColors.bind(this),
    };

    storeCardStyles() {
        const storedSnippetEls = new Set();
        for (const cardEl of this.editable.querySelectorAll(DYNAMIC_SNIPPET_CARD_SELECTOR)) {
            const snippetEl = cardEl.closest(SNIPPET_SELECTOR);
            // Without its template class, a card was just rendered and has no
            // style yet.
            if (
                !snippetEl ||
                storedSnippetEls.has(snippetEl) ||
                !cardEl.dataset.cardTemplateClass
            ) {
                continue;
            }
            const cardStyle = getDynamicSnippetCardStyle(cardEl);
            const storedCardEl = cardEl.cloneNode();
            applyDynamicSnippetCardStyle(storedCardEl, snippetEl.dataset.cardStyle);
            if (cardStyle === getDynamicSnippetCardStyle(storedCardEl)) {
                continue;
            }
            if (cardStyle) {
                snippetEl.dataset.cardStyle = cardStyle;
            } else {
                delete snippetEl.dataset.cardStyle;
            }
            // The other cards still have the previous style.
            storedSnippetEls.add(snippetEl);
        }
    }

    /**
     * Updates the shapes using the given theme colors. Done on the stored style
     * as changing a theme color removes the cards, to render them again later.
     *
     * @param {string[]} colorNames
     */
    updateShapeColors(colorNames) {
        for (const snippetEl of this.editable.querySelectorAll("section[data-card-style]")) {
            const cardStyle = JSON.parse(snippetEl.dataset.cardStyle);
            const { data, style } = cardStyle.shape || {};
            if (
                style?.includes("background-image") &&
                Object.values(data.colors || {}).some((color) => colorNames.includes(color))
            ) {
                const shapeEl = document.createElement("div");
                shapeEl.style.cssText = style;
                const shapeSrc = this.dependencies.backgroundShapeOption.getShapeSrc(data);
                shapeEl.style.backgroundImage = `url("${shapeSrc}")`;
                cardStyle.shape.style = shapeEl.style.cssText;
                snippetEl.dataset.cardStyle = JSON.stringify(cardStyle);
            }
        }
    }

    applyCardStyles(rootEl) {
        this.dependencies.domObserver.ignore(() => {
            for (const cardEl of rootEl.querySelectorAll(DYNAMIC_SNIPPET_CARD_SELECTOR)) {
                const snippetEl = cardEl.closest(SNIPPET_SELECTOR);
                applyDynamicSnippetCardStyle(cardEl, snippetEl?.dataset.cardStyle);
            }
        });
    }
}

registry
    .category("website-plugins")
    .add(DynamicSnippetCardOptionPlugin.id, DynamicSnippetCardOptionPlugin);
