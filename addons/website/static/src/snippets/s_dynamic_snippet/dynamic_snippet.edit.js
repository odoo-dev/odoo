import { DynamicSnippet } from "./dynamic_snippet";
import { registry } from "@web/core/registry";

const DynamicSnippetEdit = (I) =>
    class extends I {
        setup() {
            super.setup();
            this.withSample = true;
        }

        getConfigurationSnapshot() {
            const snapshot = super.getConfigurationSnapshot();
            if (!snapshot) {
                return snapshot;
            }
            // The card style is applied without rendering the cards again.
            const { dataset, style } = JSON.parse(snapshot);
            delete dataset.cardStyle;
            return JSON.stringify({ dataset, style });
        }
    };

registry.category("public.interactions.edit").add("website.dynamic_snippet", {
    Interaction: DynamicSnippet,
    mixin: DynamicSnippetEdit,
});
