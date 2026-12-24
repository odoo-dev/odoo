import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import {
    applyDynamicSnippetCardStyle,
    DYNAMIC_SNIPPET_CARD_SELECTOR,
} from "@website/utils/dynamic_snippets";

export class DynamicSnippetCard extends Interaction {
    static selector = DYNAMIC_SNIPPET_CARD_SELECTOR;

    start() {
        const cardStyle = this.getCardStyle();
        if (cardStyle) {
            this.applyCardStyle(cardStyle);
        }
    }

    getCardStyle() {
        return this.el.closest("section[data-snippet]")?.dataset.cardStyle;
    }

    applyCardStyle(cardStyle) {
        applyDynamicSnippetCardStyle(this.el, cardStyle);
        this.registerCleanup(() => applyDynamicSnippetCardStyle(this.el));
    }
}

registry.category("public.interactions").add("website.dynamic_snippet_card", DynamicSnippetCard);

registry.category("public.interactions.preview").add("website.dynamic_snippet_card", {
    Interaction: DynamicSnippetCard,
});
