import { usePlugin } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { renderToElement } from "@web/core/utils/render";
import { Interaction } from "@web/public/interaction";
import { BootstrapInstance } from "@web/core/utils/bootstrap_plugin";

export class ImagePopUp extends Interaction {
    static selector = "img.o_image_popup";
    dynamicContent = {
        _root: {
            "t-on-click": this.onClickImg,
        },
    };

    setup() {
        this.bootstrap = usePlugin(BootstrapInstance);
        this.registerCleanup(() => this.closeLightbox?.());
    }

    /**
     * Handles the click on an image with the 'o_image_popup' class.
     * If the image is not inside a link or a modal, opens it in a lightbox.
     * @param {MouseEvent} ev
     */
    onClickImg(ev) {
        if (ev.currentTarget.closest("a") || ev.currentTarget.closest(".modal")) {
            return;
        }

        const clone = ev.currentTarget.cloneNode(true);
        this.hasMultipleImages = false;
        const modalEl = renderToElement("website.image_mirror.lightbox", {
            images: [clone],
            index: 0,
            shouldShowControls: this.hasMultipleImages,
            getIndicatorLabel: (itemPosition, total) =>
                _t("Slide %(itemPosition)s of %(total)s", { itemPosition, total }),
        });
        this.insert(modalEl, document.body, "beforeend", false);
        const modal = this.bootstrap.getOrCreateInstance(Modal, modalEl, {
            keyboard: true,
            backdrop: true,
        });
        const closeLightbox = () => {
            this.bootstrap.disposeBootstrapInstance(modal);
            this.services["public.interactions"].stopInteractions(modalEl);
            modalEl.remove();
            if (this.closeLightbox === closeLightbox) {
                this.closeLightbox = null;
            }
        };
        this.closeLightbox = closeLightbox;
        // Not `this.addListener`: it would keep the lightbox until this
        // interaction is destroyed.
        modalEl.addEventListener("hidden.bs.modal", closeLightbox, { once: true });
        modal.show();
    }
}

registry.category("public.interactions").add("website.image_popup", ImagePopUp);
