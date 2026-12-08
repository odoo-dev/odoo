import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class RippleEffect extends Interaction {
    // [PROP] The same links as the link effects of website.scss.
    static selector = [
        ".btn, .dropdown-toggle, .dropdown-item",
        "a:not(.btn, .nav-link, .page-link, .list-group-item, .badge, .stretched-link, :has(img))",
    ].join(", ");
    dynamicContent = {
        _root: {
            "t-on-click": this.onClick,
            "t-att-class": () => ({
                o_js_ripple_effect: this.isActive,
            }),
        },
    };
    duration = 350;

    setup() {
        this.isActive = false;
        this.rippleEl = undefined;
        this.timeoutID = null;
    }

    /**
     * @param {MouseEvent} ev
     */
    onClick(ev) {
        if (!this.isEnabled()) {
            return;
        }
        if (!this.rippleEl) {
            this.rippleEl = document.createElement("span");
            this.rippleEl.classList.add("o_ripple_item");
            this.rippleEl.style.animationDuration = `${this.duration}ms`;
            this.insert(this.rippleEl, this.el);
        }

        clearTimeout(this.timeoutID);
        if (this.isActive) {
            this.isActive = false;
            this.updateContent();
        }

        const rect = this.el.getBoundingClientRect();
        const offsetY = rect.top + window.scrollY;
        const offsetX = rect.left + window.scrollX;
        // The diameter need to be recomputed because a change of window width
        // can affect the size of a button (e.g. media queries).
        // [PROP] An inline link has no client size.
        const diameter =
            Math.max(this.el.clientWidth, this.el.clientHeight) ||
            Math.max(rect.width, rect.height);

        this.rippleEl.style.width = `${diameter}px`;
        this.rippleEl.style.height = `${diameter}px`;
        this.rippleEl.style.top = `${ev.pageY - offsetY - diameter / 2}px`;
        this.rippleEl.style.left = `${ev.pageX - offsetX - diameter / 2}px`;

        this.isActive = true;
        this.timeoutID = this.waitForTimeout(() => {
            this.isActive = false;
            this.rippleEl?.remove();
            this.rippleEl = undefined;
        }, this.duration);
    }

    // A button's own click effect class wins, else the theme's `btn-click-effect`.
    isEnabled() {
        // getAttribute: an `<a>` in an inline SVG has an SVGAnimatedString className.
        const own = this.el.getAttribute("class")?.match(/\bo_btn_click_(none|ripple)\b/)?.[1];
        if (own) {
            return own === "ripple";
        }
        const style = getComputedStyle(document.documentElement);
        // What looks like a button keeps `--btn-click-effect`; the other links follow
        // `--link-click-effect` (off unless printed).
        const clickEffect = (name) => style.getPropertyValue(name).trim().replace(/['"]/g, "");
        if (!this.el.matches(".btn, .dropdown-toggle, .dropdown-item")) {
            return clickEffect("--link-click-effect") === "ripple";
        }
        // Unset: ripple, as on master.
        return clickEffect("--btn-click-effect") !== "none";
    }
}

registry.category("public.interactions").add("website.ripple_effect", RippleEffect);
