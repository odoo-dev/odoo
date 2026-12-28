import { click, contains, defineMailModels } from "@mail/../tests/mail_test_helpers";
import { describe, expect, test } from "@odoo/hoot";
import { Component, onMounted, signal, xml } from "@odoo/owl";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineMailModels();

test("click waits for the listeners of a component that focuses an element as it mounts", async () => {
    class AutofocusForm extends Component {
        static template = xml`
            <input t-ref="this.inputRef"/>
            <button t-ref="this.buttonRef">Send</button>
        `;
        buttonRef = signal.ref();
        inputRef = signal.ref();

        setup() {
            super.setup();
            onMounted(() => this.inputRef().focus());
            onMounted(() =>
                this.buttonRef().addEventListener("click", () => expect.step("clicked"))
            );
        }
    }
    const clicked = click("button:text('Send')");
    await mountWithCleanup(AutofocusForm);
    await contains("input:focus");
    await clicked;
    expect.verifySteps(["clicked"]);
});
