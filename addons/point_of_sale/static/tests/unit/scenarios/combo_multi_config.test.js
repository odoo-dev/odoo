import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { contains, mountWithCleanup } from "@web/../tests/web_test_helpers";
import {
    setupPosEnv,
    setupAndMountPosApp,
    createComboSetup,
} from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import * as Utils from "@point_of_sale/../tests/unit/ui_utils";
import { ComboConfiguratorPopup } from "@point_of_sale/app/components/popups/combo_configurator_popup/combo_configurator_popup";

definePosModels();

function createBurgerMenu(store) {
    const setup = createComboSetup(store, {
        id: 8800,
        name: "MC Burger Menu",
        price: 20,
        combos: [
            {
                name: "MC Burgers",
                items: [{ name: "MC Bacon Burger" }, { name: "MC Classic Burger" }],
            },
            {
                name: "MC Drinks",
                items: [{ name: "MC Water" }, { name: "MC Cola" }],
            },
        ],
    });
    const [bacon, classic, water, cola] = setup.comboItems;
    return { ...setup, bacon, classic, water, cola };
}

const comboParents = (order) => order.lines.filter((line) => line.combo_line_ids.length);

test("identical combo sets are merged, different ones are not", async () => {
    const store = await setupPosEnv();
    const order = store.addNewOrder();
    const { template, bacon, water, cola } = createBurgerMenu(store);
    const add = (drink) =>
        store.addLineToOrder(
            {
                product_tmpl_id: template,
                payload: [
                    [
                        { combo_item_id: bacon, qty: 1 },
                        { combo_item_id: drink, qty: 1 },
                    ],
                    [],
                ],
                qty: 1,
            },
            order
        );

    await add(water);
    await add(water);
    expect(comboParents(order)).toHaveLength(1);
    expect(comboParents(order)[0].qty).toBe(2);
    expect(comboParents(order)[0].combo_line_ids.map((l) => l.qty)).toEqual([2, 2]);
    expect(order.lines).toHaveLength(3);

    await add(cola);
    expect(comboParents(order)).toHaveLength(2);
    expect(order.lines).toHaveLength(6);
});

test("combo sets with a different discount are not merged", async () => {
    const store = await setupPosEnv();
    const order = store.addNewOrder();
    const { template, bacon, water } = createBurgerMenu(store);
    const add = () =>
        store.addLineToOrder(
            {
                product_tmpl_id: template,
                payload: [
                    [
                        { combo_item_id: bacon, qty: 1 },
                        { combo_item_id: water, qty: 1 },
                    ],
                    [],
                ],
                qty: 1,
            },
            order
        );

    await add();
    comboParents(order)[0].setDiscount(10);
    await add();
    expect(comboParents(order)).toHaveLength(2);
});

test("multi configuration popup: add, navigate and remove configurations", async () => {
    const store = await setupPosEnv();
    const { template, bacon, classic, water, cola } = createBurgerMenu(store);
    let payload;
    const popup = await mountWithCleanup(ComboConfiguratorPopup, {
        props: {
            productTemplate: template,
            multiConfig: true,
            getPayload: (p) => (payload = p),
            close: () => {},
        },
    });

    expect(".combo-config-navigation").toHaveText("1/1");
    await Utils.selectComboItems(["MC Bacon Burger", "MC Water"]);

    await contains(".combo-config-navigation .add-config").click();
    expect(".combo-config-navigation").toHaveText("2/2");
    // A new configuration starts empty
    expect(".modal label.combo-item.selected").toHaveCount(0);
    expect(".modal footer button.confirm").toHaveAttribute("disabled");
    await Utils.selectComboItems(["MC Classic Burger", "MC Cola"]);

    await contains(".combo-config-navigation .add-config").click();
    await Utils.selectComboItems(["MC Bacon Burger", "MC Cola"]);
    await contains(".combo-config-navigation .remove-config").click();
    expect(".combo-config-navigation").toHaveText("2/2");
    expect(popup.state.configs).toHaveLength(2);

    await Utils.confirmCombo();
    const itemIds = payload.map(({ items: [included] }) =>
        included.map((i) => i.combo_item_id.id).sort()
    );
    expect(itemIds).toEqual([[bacon.id, water.id].sort(), [classic.id, cola.id].sort()]);
});

test("adding several configurations from the product screen creates one set per configuration", async () => {
    const store = await setupAndMountPosApp();
    const order = store.getOrder() || store.addNewOrder();
    const { template } = createBurgerMenu(store);

    const done = store.addLineToCurrentOrder({ product_tmpl_id: template });
    await animationFrame();
    await Utils.selectComboItems(["MC Bacon Burger", "MC Water"]);
    await contains(".combo-config-navigation .add-config").click();
    await Utils.selectComboItems(["MC Bacon Burger", "MC Cola"]);
    await contains(".combo-config-navigation .add-config").click();
    await Utils.selectComboItems(["MC Bacon Burger", "MC Water"]);
    await Utils.confirmCombo();
    await done;

    // The two identical configurations are merged together
    const parents = comboParents(order);
    expect(parents.map((p) => p.qty).sort()).toEqual([1, 2]);
    expect(order.lines).toHaveLength(6);
});

// ---------------------------------------------------------------------------
// Editing a group of combo sets (`applyComboConfigurations`)
// ---------------------------------------------------------------------------

async function setupEdition() {
    const store = await setupPosEnv();
    const order = store.addNewOrder();
    const menu = createBurgerMenu(store);
    const addSet = async (...items) => {
        await store.addLineToOrder(
            {
                product_tmpl_id: menu.template,
                payload: [items.map((item) => ({ combo_item_id: item, qty: 1 })), []],
                qty: 1,
            },
            order
        );
        return store.getOrder() === order ? order.getSelectedOrderline() : null;
    };
    const config = (origin, ...items) => ({
        items: [items.map((item) => ({ combo_item_id: item, qty: 1 })), []],
        originLineUuid: origin?.uuid,
    });
    const childUuids = (parent) => parent.combo_line_ids.map((l) => l.uuid).sort();
    const content = (parent) =>
        parent.combo_line_ids.map((l) => [l.combo_item_id.id, l.qty]).sort((a, b) => a[0] - b[0]);
    return { store, order, ...menu, addSet, config, childUuids, content };
}

test("edit flow A: one configuration of a set changes", async () => {
    const { store, order, bacon, water, cola, addSet, config, childUuids, content } =
        await setupEdition();
    await addSet(bacon, water);
    const s1 = comboParents(order)[0];
    await addSet(bacon, water);
    expect(s1.qty).toBe(2);
    const children = childUuids(s1);

    store.applyComboConfigurations(
        order,
        [s1],
        [config(s1, bacon, water), config(s1, bacon, cola)]
    );

    const [kept, created] = comboParents(order);
    expect(kept).toBe(s1);
    expect(s1.qty).toBe(1);
    expect(childUuids(s1)).toEqual(children);
    expect(content(s1)).toEqual([
        [bacon.id, 1],
        [water.id, 1],
    ]);
    expect(created.qty).toBe(1);
    expect(content(created)).toEqual([
        [bacon.id, 1],
        [cola.id, 1],
    ]);
    expect(order.lines).toHaveLength(6);
});

test("edit flow B: the only configuration of a set changes, the set is replaced", async () => {
    const { store, order, bacon, water, cola, addSet, config, content } = await setupEdition();
    await addSet(bacon, water);
    const s1 = comboParents(order)[0];
    s1.setNote("no ice");
    s1.setCustomerNote("for Tom");

    // The children of a set are never rewritten: fiscal modules track changes per line
    const [created] = store.applyComboConfigurations(order, [s1], [config(s1, bacon, cola)]);

    expect(comboParents(order)).toEqual([created]);
    expect(created).not.toBe(s1);
    expect(content(created)).toEqual([
        [bacon.id, 1],
        [cola.id, 1],
    ]);
    expect(created.getNote()).toBe("no ice");
    expect(created.getCustomerNote()).toBe("for Tom");
    expect(order.lines).toHaveLength(3);
});

test("edit: a changed configuration is not merged into a set with other notes", async () => {
    const { store, order, bacon, water, cola, addSet, config, content } = await setupEdition();
    await addSet(bacon, water);
    const s1 = comboParents(order)[0];
    s1.setNote("no ice");
    await addSet(bacon, cola);
    const [, s2] = comboParents(order);

    store.applyComboConfigurations(
        order,
        [s1, s2],
        [config(s1, bacon, cola), config(s2, bacon, cola)]
    );

    const [kept, created] = comboParents(order);
    expect(kept).toBe(s2);
    expect(created.getNote()).toBe("no ice");
    expect(content(created)).toEqual(content(s2));
    expect([s2.qty, created.qty]).toEqual([1, 1]);
});

test("edit flow C: a configuration becomes identical to another set, they are merged", async () => {
    const { store, order, bacon, water, cola, addSet, config } = await setupEdition();
    await addSet(bacon, water);
    await addSet(bacon, cola);
    const [s1, s2] = comboParents(order);

    store.applyComboConfigurations(
        order,
        [s1, s2],
        [config(s1, bacon, water), config(s2, bacon, water)]
    );

    expect(comboParents(order)).toEqual([s1]);
    expect(s1.qty).toBe(2);
    expect(order.lines).toHaveLength(3);
});

test("edit flow D: swapping two configurations changes nothing", async () => {
    const { store, order, bacon, classic, water, cola, addSet, config, childUuids } =
        await setupEdition();
    await addSet(bacon, water);
    await addSet(classic, cola);
    const [s1, s2] = comboParents(order);
    const before = [childUuids(s1), childUuids(s2)];

    store.applyComboConfigurations(
        order,
        [s1, s2],
        [config(s1, classic, cola), config(s2, bacon, water)]
    );

    expect(comboParents(order)).toEqual([s1, s2]);
    expect([childUuids(s1), childUuids(s2)]).toEqual(before);
    expect([s1.qty, s2.qty]).toEqual([1, 1]);
});

test("edit flow E: all configurations of a set change", async () => {
    const { store, order, bacon, classic, water, cola, addSet, config, content } =
        await setupEdition();
    await addSet(bacon, water);
    await addSet(bacon, water);
    const s1 = comboParents(order)[0];

    store.applyComboConfigurations(
        order,
        [s1],
        [config(s1, bacon, cola), config(s1, classic, cola)]
    );

    const parents = comboParents(order);
    expect(parents).not.toInclude(s1);
    expect(parents.map((p) => p.qty)).toEqual([1, 1]);
    expect(parents.map(content)).toEqual([
        [
            [bacon.id, 1],
            [cola.id, 1],
        ],
        [
            [classic.id, 1],
            [cola.id, 1],
        ],
    ]);
});

test("edit: sets only differing by their note are kept apart", async () => {
    const { store, order, bacon, water, addSet, config } = await setupEdition();
    await addSet(bacon, water);
    const s1 = comboParents(order)[0];
    s1.setNote("no ice");
    await addSet(bacon, water);
    const [, s2] = comboParents(order);
    expect(s2).not.toBe(undefined);

    store.applyComboConfigurations(
        order,
        [s1, s2],
        [config(s1, bacon, water), config(s2, bacon, water)]
    );

    expect(comboParents(order)).toEqual([s1, s2]);
    expect([s1.qty, s2.qty]).toEqual([1, 1]);
});

test("long press edition: change the second configuration of a combo with quantity 2", async () => {
    const store = await setupAndMountPosApp();
    const order = store.getOrder() || store.addNewOrder();
    const { template, bacon, water, cola } = createBurgerMenu(store);
    await store.addLineToCurrentOrder({
        product_tmpl_id: template,
        payload: [
            [
                { combo_item_id: bacon, qty: 1 },
                { combo_item_id: water, qty: 1 },
            ],
            [],
        ],
    });
    const parent = comboParents(order)[0];
    parent.setQuantity(2, true);

    const done = store.editComboGroup(order, parent.combo_line_ids[0]);
    await animationFrame();
    expect(".combo-config-navigation").toHaveText("1/2");
    expect(".modal label.combo-item.selected").toHaveCount(2);
    await contains(".combo-config-navigation .next-config").click();
    expect(".combo-config-navigation").toHaveText("2/2");
    await Utils.selectComboItem("MC Cola");
    await Utils.confirmCombo();
    expect(await done).toBe(true);

    const parents = comboParents(order);
    expect(parents.map((p) => p.qty)).toEqual([1, 1]);
    const items = parents.flatMap((p) => p.combo_line_ids.map((l) => l.combo_item_id.id));
    expect(items.sort()).toEqual([bacon.id, bacon.id, water.id, cola.id].sort());
    expect(order.getSelectedOrderline()).toBe(parent);
});

// ---------------------------------------------------------------------------
// Grouped display in the order summary and numpad behaviour
// ---------------------------------------------------------------------------

async function setupGroupedCart() {
    const store = await setupAndMountPosApp();
    const order = store.getOrder() || store.addNewOrder();
    const menu = createBurgerMenu(store);
    // On mobile, display the cart
    await Utils.ensurePane("left");
    const addSet = (...items) =>
        store.addLineToCurrentOrder({
            product_tmpl_id: menu.template,
            payload: [items.map((item) => ({ combo_item_id: item, qty: 1 })), []],
        });
    return { store, order, ...menu, addSet };
}

test("order summary: a single combo set keeps the usual display", async () => {
    const { bacon, water, addSet } = await setupGroupedCart();
    await addSet(bacon, water);
    await animationFrame();
    expect(".orderline-combo-group-header").toHaveCount(0);
    expect(".orderline-combo-set").toHaveCount(0);
    expect(".orderline.orderline-combo").toHaveCount(2);
});

test("order summary: different combo sets of a same combo are displayed as one line", async () => {
    const { order, bacon, water, cola, addSet } = await setupGroupedCart();
    await addSet(bacon, water);
    await addSet(bacon, water);
    await addSet(bacon, cola);
    await animationFrame();

    expect(".orderline-combo-group-header").toHaveCount(1);
    expect(".orderline-combo-group-header .qty").toHaveText("3");
    expect(".orderline-combo-group-header .product-name").toHaveText(/MC Burger Menu/);
    expect(".orderline-combo-set").toHaveCount(2);
    expect(".orderline-combo-set:eq(0) .product-name").toHaveText(/^2\s*Combo 1$/);
    expect(".orderline-combo-set:eq(1) .product-name").toHaveText(/^1\s*Combo 2$/);
    expect(".orderline.orderline-combo.ms-5").toHaveCount(4);
    expect(comboParents(order)).toHaveLength(2);
});

test("numpad on a combo group header: quantity ignored, discount applied to every set", async () => {
    const { store, order, bacon, water, cola, addSet } = await setupGroupedCart();
    await addSet(bacon, water);
    await addSet(bacon, cola);
    await animationFrame();
    const [s1, s2] = comboParents(order);

    await contains(".orderline-combo-group-header").click();
    expect(".orderline-combo-group-header").toHaveClass("selected");
    expect(".orderline-combo-set.selected").toHaveCount(0);
    expect(order.getSelectedOrderline()).toBe(s1);

    await Utils.sendBufferKeys("5");
    expect([s1.qty, s2.qty]).toEqual([1, 1]);

    store.numpadMode = "discount";
    await Utils.sendBufferKeys("1", "0");
    expect([s1.discount, s2.discount]).toEqual([10, 10]);
    expect(s1.combo_line_ids.every((l) => l.discount === 10)).toBe(true);
    expect(s2.combo_line_ids.every((l) => l.discount === 10)).toBe(true);
    // Same discount on every set: still one group, still selected
    expect(".orderline-combo-group-header").toHaveClass("selected");
});

test("numpad on a combo set row: the quantity of this set only is changed", async () => {
    const { order, bacon, water, cola, addSet } = await setupGroupedCart();
    await addSet(bacon, water);
    await addSet(bacon, cola);
    await animationFrame();
    const [s1, s2] = comboParents(order);

    // The last added set is selected: select the first one
    await contains(".orderline-combo-set:eq(0)").click();
    expect(".orderline-combo-set:eq(0)").toHaveClass("selected");
    expect(".orderline-combo-set:eq(1)").not.toHaveClass("selected");
    expect(".orderline-combo-group-header").not.toHaveClass("selected");
    expect(order.getSelectedOrderline()).toBe(s1);

    await Utils.sendBufferKeys("3");
    expect([s1.qty, s2.qty]).toEqual([3, 1]);
    expect(s1.combo_line_ids.map((l) => l.qty)).toEqual([3, 3]);
    expect(".orderline-combo-group-header .qty").toHaveText("4");
});
