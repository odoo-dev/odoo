import { setupInteractionWhiteList, startInteractions } from "@web/../tests/public/helpers";

import { describe, expect, test } from "@odoo/hoot";
import { animationFrame, queryAllAttributes, queryAllTexts, queryOne } from "@odoo/hoot-dom";

import { contains, onRpc } from "@web/../tests/web_test_helpers";

setupInteractionWhiteList(["website.form", "website.form.multi_checkbox_dropdown"]);

describe.current.tags("interaction_dev");

const RECORDS = [
    { id: 1, label: "One" },
    { id: 2, label: "Two" },
];

/**
 * Starts a form with a checkbox list displayed as a dropdown, as rendered by
 * the website builder.
 *
 * @param {number[]} checkedIds ids of the initially checked records
 */
async function startForm(checkedIds) {
    const hiddenIf = (isHidden) => (isHidden ? "d-none" : "");
    const placeholderClass = hiddenIf(checkedIds.length);
    const removeAllClass = hiddenIf(!checkedIds.length);
    const pills = RECORDS.map(
        ({ id, label }) => `
            <span class="s_website_form_multiple_pill ${hiddenIf(!checkedIds.includes(id))}"
                data-value="${id}">
                ${label}
                <button type="button" class="s_website_form_multiple_pill_remove"></button>
            </span>`
    ).join("");
    const checkboxes = RECORDS.map(
        ({ id, label }) => `
            <div class="checkbox">
                <div class="form-check">
                    <input type="checkbox" class="s_website_form_input form-check-input"
                        id="m2m${id}" name="m2m_field" value="${id}"
                        ${checkedIds.includes(id) ? "checked" : ""}/>
                    <label class="form-check-label" for="m2m${id}">${label}</label>
                </div>
            </div>`
    ).join("");
    const { core } = await startInteractions(`
        <section class="s_website_form">
            <form action="/website/form/" data-model_name="mail.mail">
                <div class="s_website_form_field" data-type="many2many">
                    <div class="s_website_form_multiple dropdown" data-name="m2m_field"
                        data-display="dropdown">
                        <div class="s_website_form_multiple_pills form-select">
                            <span class="s_website_form_multiple_placeholder ${placeholderClass}">
                                Select...
                            </span>
                            ${pills}
                            <button type="button"
                                class="s_website_form_multiple_remove_all ${removeAllClass}">
                            </button>
                            <button type="button" data-bs-toggle="dropdown"
                                data-bs-auto-close="outside"></button>
                            <div class="dropdown-menu">
                                <button type="button"
                                    class="s_website_form_multiple_toggle_all dropdown-item">
                                    Select all
                                </button>
                                ${checkboxes}
                            </div>
                        </div>
                    </div>
                </div>
                <span id="s_website_form_result"></span>
                <a href="#" class="s_website_form_send">Submit</a>
            </form>
        </section>
    `);
    expect(core.interactions).toHaveLength(2);
    return core;
}

const openDropdown = () => contains("[data-bs-toggle='dropdown']").click();
const clickCheckbox = (id) => contains(`.s_website_form_input[value='${id}']`).click();

/**
 * Asserts the state of the whole widget against the expected selection.
 *
 * @param {number[]} checkedIds ids of the expected checked records
 */
function expectSelection(checkedIds) {
    const checkedValues = checkedIds.map(String).sort();
    const hasSelection = checkedIds.length > 0;
    const areAllSelected = checkedIds.length === RECORDS.length;
    expect(queryAllAttributes(".s_website_form_input:checked", "value")).toEqual(checkedValues);
    expect(
        queryAllAttributes(".s_website_form_multiple_pill:not(.d-none)", "data-value").sort()
    ).toEqual(checkedValues);
    expect(".s_website_form_multiple_placeholder:not(.d-none)").toHaveCount(hasSelection ? 0 : 1);
    expect(".s_website_form_multiple_remove_all:not(.d-none)").toHaveCount(hasSelection ? 1 : 0);
    expect(".s_website_form_multiple_toggle_all").toHaveText(
        areAllSelected ? "Deselect all" : "Select all"
    );
}

/**
 * @param {string[]} labels labels of the visible pills, in display order
 */
function expectPills(labels) {
    expect(queryAllTexts(".s_website_form_multiple_pill:not(.d-none)")).toEqual(labels);
}

test("initial state reflects the checked checkboxes", async () => {
    await startForm([1]);
    expectSelection([1]);
});

test("checking a checkbox shows its pill", async () => {
    await startForm([1]);
    await openDropdown();
    await clickCheckbox(2);
    expectSelection([1, 2]);
    await clickCheckbox(1);
    expectSelection([2]);
});

test("pills follow the selection order", async () => {
    await startForm([1]);
    await openDropdown();
    await clickCheckbox(2);
    expectPills(["One", "Two"]);
    await clickCheckbox(1);
    await clickCheckbox(1);
    expectPills(["Two", "One"]);
});

test("removing a pill unchecks only its checkbox", async () => {
    await startForm([1, 2]);
    await contains(
        ".s_website_form_multiple_pill[data-value='1'] .s_website_form_multiple_pill_remove"
    ).click();
    expectSelection([2]);
    expect("[data-bs-toggle='dropdown']").toBeFocused();
});

test("'Select all' checks every checkbox & 'Deselect all' unchecks them", async () => {
    await startForm([1]);
    await openDropdown();
    await contains(".s_website_form_multiple_toggle_all").click();
    expectSelection([1, 2]);
    await contains(".s_website_form_multiple_toggle_all").click();
    expectSelection([]);
});

test("'Select all' shows the newly selected pills last", async () => {
    await startForm([2]);
    await openDropdown();
    await contains(".s_website_form_multiple_toggle_all").click();
    expectPills(["Two", "One"]);
});

test("'Remove all' unchecks every checkbox", async () => {
    await startForm([1, 2]);
    await contains(".s_website_form_multiple_remove_all").click();
    expectSelection([]);
    expect("[data-bs-toggle='dropdown']").toBeFocused();
});

test("cleanup restores the initial selection and the pills order", async () => {
    const core = await startForm([1]);
    await openDropdown();
    await clickCheckbox(1);
    await clickCheckbox(2);
    await clickCheckbox(1);
    expectPills(["Two", "One"]);
    core.stopInteractions();
    expectSelection([1]);
    expect(".dropdown-menu").not.toHaveClass("show");
    expect(queryAllAttributes(".s_website_form_multiple_pill", "data-value")).toEqual(["1", "2"]);
});

test("form reset restores the initial selection and the pills order", async () => {
    await startForm([1, 2]);
    await openDropdown();
    await clickCheckbox(1);
    await clickCheckbox(1);
    expectPills(["Two", "One"]);
    await clickCheckbox(2);
    expectSelection([1]);
    queryOne("form").reset();
    await animationFrame();
    expectSelection([1, 2]);
    expectPills(["One", "Two"]);
});

test("form submits the checked values", async () => {
    onRpc("/website/form/mail.mail", async (request) => {
        expect((await request.formData()).getAll("m2m_field")).toEqual(["1,2"]);
        expect.step("submitted");
    });
    // Values are submitted in rendering order, whatever the selection order.
    await startForm([2]);
    await openDropdown();
    await clickCheckbox(1);
    await contains(".s_website_form_send").click();
    expect.verifySteps(["submitted"]);
});

test("programmatic selection changes dispatch a bubbling input event", async () => {
    await startForm([1]);
    const inputTargets = [];
    queryOne("form").addEventListener("input", (ev) => inputTargets.push(ev.target));
    await contains(
        ".s_website_form_multiple_pill[data-value='1'] .s_website_form_multiple_pill_remove"
    ).click();
    expect(inputTargets).toHaveLength(1);
    expect(inputTargets[0]).toBe(queryOne(".s_website_form_multiple"));
    await openDropdown();
    await contains(".s_website_form_multiple_toggle_all").click();
    expect(inputTargets).toHaveLength(2);
});
