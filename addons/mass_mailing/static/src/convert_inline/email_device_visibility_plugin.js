import { Plugin } from "@mail/convert_inline/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";

const MOBILE_HIDDEN_CLASS = "o_snippet_mobile_invisible";
const DESKTOP_HIDDEN_CLASS = "o_snippet_desktop_invisible";

export class DeviceVisibilityPlugin extends Plugin {
    static id = "deviceVisibility";
    static dependencies = ["render", "responsive"];
    resources = {
        on_will_start_conversion_handlers: this.revealDeviceHiddenElements.bind(this),
        // Run after the other analyses to narrow down a responsive subtree
        // that may have been requested by another strategy (e.g. mosaic).
        element_layout_analysis_processors: withSequence(
            100,
            this.analyzeDeviceVisibility.bind(this)
        ),
    };

    /**
     * Removes the responsive display classes of the device hidden elements so
     * that they are measured with their real dimensions on both the desktop
     * and the mobile layouts, instead of being discarded as invisible.
     */
    revealDeviceHiddenElements() {
        const deviceHiddenEls = this.config.reference.querySelectorAll(
            `.${MOBILE_HIDDEN_CLASS}, .${DESKTOP_HIDDEN_CLASS}`
        );
        for (const el of deviceHiddenEls) {
            const responsiveDisplayClasses = [...el.classList].filter((className) =>
                className.startsWith("d-md-")
            );
            el.classList.remove("d-none", ...responsiveDisplayClasses);
        }
    }

    /**
     * Only builds the responsive subtree variant of the device on which the
     * element is visible, so that it is wrapped in a desktop only or a mobile
     * only layout.
     */
    analyzeDeviceVisibility(defaultEmailNodeArguments, { referenceNode }) {
        const { analysis } = defaultEmailNodeArguments;
        if (
            referenceNode.nodeType !== Node.ELEMENT_NODE ||
            this.getSubtreeVariant(analysis, "responsiveSubtree")
        ) {
            return defaultEmailNodeArguments;
        }
        let visibleVariant;
        if (referenceNode.classList.contains(DESKTOP_HIDDEN_CLASS)) {
            visibleVariant = "mobile";
        } else if (referenceNode.classList.contains(MOBILE_HIDDEN_CLASS)) {
            visibleVariant = "desktop";
        } else {
            return defaultEmailNodeArguments;
        }
        const { subtree } = analysis.buildDirectives;
        if (subtree?.type === "responsiveSubtree") {
            subtree.variants = subtree.variants.filter((variant) => variant === visibleVariant);
        } else {
            const directives = this.getResponsiveSubtreeDirectives();
            directives.subtree.variants = [visibleVariant];
            Object.assign(analysis.buildDirectives, directives);
        }
        return defaultEmailNodeArguments;
    }
}

registry
    .category("mass-mailing-html-conversion-plugins")
    .add(DeviceVisibilityPlugin.id, DeviceVisibilityPlugin);
