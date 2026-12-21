import { expect, test } from "@odoo/hoot";
import { click, edit, keyDown, queryOne } from "@odoo/hoot-dom";
import { animationFrame, tick } from "@odoo/hoot-mock";
import { Component, proxy, signal, useProps, xml } from "@odoo/owl";
import { getService, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { useDateTimePicker } from "@web/core/datetime/datetime_picker_hook";
import { usePopover } from "@web/core/popover/popover_hook";

const { DateTime } = luxon;

/**
 * @param {() => any} setup
 */
const mountInput = async (setup) => {
    await mountWithCleanup(Root, { props: { setup } });
};

class Root extends Component {
    static components = { DateTimeInput };
    static template = xml`<input type="text" class="datetime_hook_input" t-ref="this.startDateRef"/>`;
    props = useProps();

    startDateRef = signal.ref();

    setup() {
        this.props.setup(this.startDateRef);
    }
}

test("reactivity: update inert object", async () => {
    const pickerProps = {
        value: false,
        type: "date",
    };

    await mountInput((startDateRef) => {
        useDateTimePicker({ inputRefs: [startDateRef], pickerProps });
    });

    expect(".datetime_hook_input").toHaveValue("");

    pickerProps.value = DateTime.fromSQL("2023-06-06");
    await tick();

    expect(".datetime_hook_input").toHaveText("");
});

test("reactivity: useState & update getter object", async () => {
    const pickerProps = proxy({
        value: false,
        type: "date",
    });

    await mountInput((startDateRef) => {
        const state = proxy(pickerProps);
        state.value; // artificially subscribe to value

        useDateTimePicker({
            inputRefs: [startDateRef],
            get pickerProps() {
                return pickerProps;
            },
        });
    });

    expect(".datetime_hook_input").toHaveValue("");

    pickerProps.value = DateTime.fromSQL("2023-06-06");
    await animationFrame();

    expect(".datetime_hook_input").toHaveValue("06/06/2023");
});

test("getter-only undefined props do not prevent service defaults", async () => {
    let pickerProps;
    const defaultPickerProps = {
        value: false,
        type: "date",
    };
    Object.defineProperty(defaultPickerProps, "onReset", {
        enumerable: true,
        get: () => undefined,
    });

    await mountInput((startDateRef) => {
        pickerProps = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: defaultPickerProps,
        }).state;
    });

    expect(pickerProps.onReset).toBeOfType("function");
});

test("reactivity: update the value signals returned by the hook", async () => {
    let picker;
    const defaultPickerProps = {
        value: false,
        type: "date",
    };

    await mountInput((startDateRef) => {
        picker = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: defaultPickerProps,
        });
    });

    expect(".datetime_hook_input").toHaveValue("");
    expect(picker.state.value).toBe(false);

    picker.startValue.set(DateTime.fromSQL("2023-06-06"));
    await tick();

    expect(".datetime_hook_input").toHaveValue("06/06/2023");
    expect(picker.state.value.toSQL().split(" ")[0]).toBe("2023-06-06");
});

test("setting both value signals applies the range once", async () => {
    const getShortDate = (date) => date.toSQL().split(" ")[0];

    let picker;
    class RangeInputs extends Component {
        static template = xml`
            <div>
                <input type="text" class="start" t-ref="this.startRef"/>
                <input type="text" class="end" t-ref="this.endRef"/>
            </div>
        `;

        startRef = signal.ref();
        endRef = signal.ref();

        setup() {
            picker = useDateTimePicker({
                inputRefs: [this.startRef, this.endRef],
                pickerProps: { value: [false, false], type: "date", range: true },
                onApply: (value) => expect.step(value.map(getShortDate)),
            });
        }
    }

    await mountWithCleanup(RangeInputs);

    picker.startValue.set(DateTime.fromSQL("2023-06-06"));
    picker.endValue.set(DateTime.fromSQL("2023-07-07"));
    expect(".start").toHaveValue("06/06/2023");
    expect(".end").toHaveValue("07/07/2023");

    await tick();
    expect.verifySteps([["2023-06-06", "2023-07-07"]]);
});

test("returned value is updated when input has changed", async () => {
    let pickerProps;
    const defaultPickerProps = {
        value: false,
        type: "date",
    };

    await mountInput((startDateRef) => {
        pickerProps = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: defaultPickerProps,
        }).state;
    });

    expect(".datetime_hook_input").toHaveValue("");
    expect(pickerProps.value).toBe(false);
    await click(".datetime_hook_input");
    await edit("06/06/2023");
    await click(document.body);

    expect(pickerProps.value.toSQL().split(" ")[0]).toBe("2023-06-06");
});

test("value is not updated if it did not change", async () => {
    const getShortDate = (date) => date.toSQL().split(" ")[0];

    let pickerProps;
    const defaultPickerProps = {
        value: DateTime.fromSQL("2023-06-06"),
        type: "date",
    };

    await mountInput((startDateRef) => {
        pickerProps = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: defaultPickerProps,
            onApply: (value) => {
                expect.step(getShortDate(value));
            },
        }).state;
    });

    expect(".datetime_hook_input").toHaveValue("06/06/2023");
    expect(getShortDate(pickerProps.value)).toBe("2023-06-06");

    await click(".datetime_hook_input");
    await edit("06/06/2023");
    await click(document.body);

    expect(getShortDate(pickerProps.value)).toBe("2023-06-06");
    expect.verifySteps([]);

    await click(".datetime_hook_input");
    await edit("07/07/2023");
    await click(document.body);

    expect(getShortDate(pickerProps.value)).toBe("2023-07-07");
    expect.verifySteps(["2023-07-07"]);
});

test("value is applied when pressing Enter after typing without opening the picker", async () => {
    const getShortDate = (date) => date.toSQL().split(" ")[0];

    let pickerProps;
    const defaultPickerProps = {
        value: DateTime.fromSQL("2023-06-06"),
        type: "date",
    };

    await mountInput((startDateRef) => {
        pickerProps = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: defaultPickerProps,
            onApply: (value) => {
                expect.step(getShortDate(value));
            },
        }).state;
    });

    expect(".datetime_hook_input").toHaveValue("06/06/2023");

    // Focus the input directly (as opposed to clicking on it) so that the
    // picker popover never opens, then type a new date with `keyDown`
    // (as opposed to `fill`/`edit`) and press Enter, without ever blurring
    // the input.

    document.querySelector(".datetime_hook_input").focus();
    for (const char of "07/07/2023") {
        await keyDown(char);
    }
    await keyDown("Enter");
    await animationFrame();

    expect(".datetime_hook_input").toHaveValue("07/07/2023");
    expect(getShortDate(pickerProps.value)).toBe("2023-07-07");
    expect.verifySteps(["2023-07-07"]);
});

test("close popover when owner component is unmounted", async () => {
    class Child extends Component {
        static components = { DateTimeInput };
        static template = xml`
            <div>
                <input type="text" class="datetime_hook_input" t-ref="this.startDateRef"/>
            </div>
        `;

        startDateRef = signal.ref();

        setup() {
            useDateTimePicker({
                inputRefs: [this.startDateRef],
                createPopover: usePopover,
                pickerProps: {
                    value: [false, false],
                    type: "date",
                    range: true,
                },
            });
        }
    }

    const { resolve: hidePopover, promise } = Promise.withResolvers();

    class DateTimeToggler extends Component {
        static components = { Child };
        static template = xml`<Child t-if="!this.state.hidden"/>`;

        setup() {
            this.state = proxy({
                hidden: false,
            });
            promise.then(() => {
                this.state.hidden = true;
            });
        }
    }

    await mountWithCleanup(DateTimeToggler);

    await click("input.datetime_hook_input");
    await animationFrame();
    expect(".o_datetime_picker").toHaveCount(1);

    // we can't simply add a button because `useClickAway` will be triggered, thus closing the popover properly
    hidePopover();
    await animationFrame();
    await animationFrame();
    expect(".o_datetime_picker").toHaveCount(0);
});

test("opening a picker closes the open one", async () => {
    const pickers = [];

    class TwoPickers extends Component {
        static template = xml`
            <div>
                <input type="text" t-ref="this.firstRef"/>
                <input type="text" t-ref="this.secondRef"/>
            </div>
        `;

        firstRef = signal.ref();
        secondRef = signal.ref();

        setup() {
            for (const [name, ref] of [
                ["first", this.firstRef],
                ["second", this.secondRef],
            ]) {
                const picker = useDateTimePicker({
                    inputRefs: [ref],
                    pickerProps: { value: false, type: "date" },
                    onClose: () => expect.step(`${name} closed`),
                });
                pickers.push(picker);
            }
        }
    }

    await mountWithCleanup(TwoPickers);

    // Open programmatically: a click on the second input would close the
    // first picker by clicking away
    pickers[0].open(0);
    await animationFrame();
    expect(".o_datetime_picker").toHaveCount(1);

    pickers[1].open(0);
    await animationFrame();
    expect(".o_datetime_picker").toHaveCount(1);
    expect(pickers[0].isOpen()).toBe(false);
    expect(pickers[1].isOpen()).toBe(true);
    expect.verifySteps(["first closed"]);
});

test("opening a picker does not close the destroyed ones", async () => {
    class TwoInputs extends Component {
        static template = xml`
            <div>
                <input type="text" class="first"/>
                <input type="text" class="second"/>
            </div>
        `;
    }

    await mountWithCleanup(TwoInputs);

    // Created outside any component, like the pickers of the interactions
    const [first, second] = ["first", "second"].map((name) =>
        getService("datetime_picker").create({
            target: queryOne(`.${name}`),
            pickerProps: { value: false, type: "date" },
            onClose: () => expect.step(`${name} closed`),
        })
    );

    first.open(0);
    await animationFrame();
    first.destroy();
    second.open(0);
    await animationFrame();
    expect.verifySteps([]);

    first.close();
    second.close();
    await animationFrame();
    expect.verifySteps(["first closed", "second closed"]);
});

test("the focused input is highlighted while the picker is open", async () => {
    let picker;

    await mountInput((startDateRef) => {
        picker = useDateTimePicker({
            inputRefs: [startDateRef],
            pickerProps: { value: false, type: "date" },
        });
    });

    await click(".datetime_hook_input");
    await animationFrame();
    expect(picker.isOpen()).toBe(true);
    expect(".datetime_hook_input").toHaveClass("text-primary");

    picker.close();
    await animationFrame();
    expect(picker.isOpen()).toBe(false);
    expect(".datetime_hook_input").not.toHaveClass("text-primary");
});

test("hide reset button in datetime picker popover", async () => {
    const pickerProps = {
        type: "datetime",
        value: DateTime.fromSQL("2026-09-05"),
    };

    await mountInput((startDateRef) => {
        useDateTimePicker({ inputRefs: [startDateRef], pickerProps, showResetButton: false });
    });

    await click("input.datetime_hook_input");
    await animationFrame();

    expect(".o_datetime_picker").toHaveCount(1);
    expect(".o_datetime_buttons button[title='Clear']").toHaveCount(0);
});
