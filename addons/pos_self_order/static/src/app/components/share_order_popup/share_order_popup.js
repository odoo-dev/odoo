import { Component, useProps, t } from "@odoo/owl";
import { generateQRCodeDataUrl } from "@point_of_sale/utils";

/**
 * Shows the dynamic QR code of the order on a guest's phone: the guests seated at the table
 * scan it to join the order, without asking the staff for the QR code again.
 */
export class ShareOrderPopup extends Component {
    static template = "pos_self_order.ShareOrderPopup";
    props = useProps({
        url: t.string(),
        tableNumber: t.or([t.string(), t.number()]).optional(),
        close: t.function(),
    });

    get qrCode() {
        return generateQRCodeDataUrl(this.props.url, { width: 240, height: 240 });
    }
}
