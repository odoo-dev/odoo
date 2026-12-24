import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BackgroundShapeOption } from "@html_builder/plugins/background_option/background_shape_option";
import { onWillDestroy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { DYNAMIC_SNIPPET_CARD_SELECTOR } from "@website/utils/dynamic_snippets";

export class DynamicSnippetCardOption extends BaseOptionComponent {
    static id = "dynamic_snippet_card_option";
    static template = "website.DynamicSnippetCardOption";
    static components = { BackgroundShapeOption };
    static dependencies = ["builderOptions", "operation"];

    setup() {
        super.setup();
        // Kept because a removed card cannot reach its snippet anymore.
        const snippetEl = this.env.getEditingElement().closest("section[data-snippet]");
        if (!snippetEl) {
            return;
        }
        // As an operation, to end a preview first: the panel cannot move during
        // one, and the next change would be lost with the removed card.
        const observer = new MutationObserver(() =>
            this.dependencies.operation.next(() => this.followRenderedCard(snippetEl), {
                withLoadingEffect: false,
            })
        );
        // Set once per card, when its style is applied: an option must not edit
        // a new card before that.
        observer.observe(snippetEl, {
            attributeFilter: ["data-card-template-class"],
            subtree: true,
        });
        onWillDestroy(() => observer.disconnect());
    }

    /**
     * Moves the panel to a new card if its card was removed, as the cards are
     * rendered again without a commit when the screen size changes.
     *
     * @param {HTMLElement} snippetEl
     */
    followRenderedCard(snippetEl) {
        const { builderOptions } = this.dependencies;
        // Not the card of this component: the panel may already have moved.
        const panelEl = builderOptions.getContainers().at(-1)?.element;
        const newCardEl = snippetEl.querySelector(
            `${DYNAMIC_SNIPPET_CARD_SELECTOR}[data-card-template-class]`
        );
        if (panelEl && !panelEl.isConnected && newCardEl) {
            builderOptions.updateContainers(newCardEl);
        }
    }
}

registry.category("website-options").add(DynamicSnippetCardOption.id, DynamicSnippetCardOption);
