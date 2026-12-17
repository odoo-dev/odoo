import { onMounted, signal } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";

patch(X2ManyField.prototype, {
    setup() {
        super.setup();
        this.searchRef = signal.ref();
        onMounted(() => {
            this.searchRef().focus();
        });
    },
});
