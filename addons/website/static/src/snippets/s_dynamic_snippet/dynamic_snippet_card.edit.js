import { registry } from "@web/core/registry";
import { DynamicSnippetCard } from "./dynamic_snippet_card";

const DynamicSnippetCardEdit = (I) =>
    class extends I {
        start() {
            // Even without a style, to record the template's class and style.
            this.applyCardStyle(this.getCardStyle());
        }

        // Never restart on refresh: it is asynchronous, so an option could run
        // on a card without its style in the meantime.
        getConfigurationSnapshot() {
            return "";
        }
    };

registry.category("public.interactions.edit").add("website.dynamic_snippet_card", {
    Interaction: DynamicSnippetCard,
    mixin: DynamicSnippetCardEdit,
});
