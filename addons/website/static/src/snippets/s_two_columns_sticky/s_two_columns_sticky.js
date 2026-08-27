import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class TwoColumnsSticky extends Interaction {
    static selector = ".s_two_columns_sticky";
    dynamicContent = {
        ".s_two_columns_sticky_sticky": {
            "t-att-style": () => ({
                top: `${this.position}px`,
            }),
        },
    };

    setup() {
        this.position = 20;
    }

    start() {
        this.updatePosition();
        this.registerCleanup(
            this.services.website_menus.registerCallback(this.updatePosition.bind(this))
        );
    }

    updatePosition() {
        this.position = 20;
        for (const el of this.el.ownerDocument.querySelectorAll(".o_top_fixed_element")) {
            this.position += el.getBoundingClientRect().bottom;
        }
        this.updateContent();
    }
}

registry.category("public.interactions").add("website.two_columns_sticky", TwoColumnsSticky);

registry.category("public.interactions.edit").add("website.two_columns_sticky", {
    Interaction: TwoColumnsSticky,
});
