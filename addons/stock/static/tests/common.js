import { beforeEach } from "@odoo/hoot";
import { serverState } from "@web/../tests/web_test_helpers";
import { ProductProduct } from "@product/../tests/mock_server/mock_models/product_product";
import { ProductTemplate } from "@product/../tests/mock_server/mock_models/product_template";
import { defineStockModels } from "./helpers";
import { StockLocation } from "./mock_server/mock_models/stock_location";
import { StockMove } from "./mock_server/mock_models/stock_move";
import { StockQuant } from "./mock_server/mock_models/stock_quant";
import { StockWarehouse } from "./mock_server/mock_models/stock_warehouse";
import { UomUom } from "./mock_server/mock_models/uom_uom";

/**
 * Shared data and helpers of stock's Hoot tests: the counterpart of
 * `TestStockCommon` (addons/stock/tests/common.py), with the same names. Add
 * more only once a test needs it.
 *
 * The helpers only add records to the mock models: call them before mounting
 * anything. No business logic runs, so a test gives the values the server would
 * have computed (eg. a move's `state`).
 */

//-----------------------------------------------------------------------------
// Data
//-----------------------------------------------------------------------------

const uomUnit = { id: 1, name: "Units" };
const warehouse = { id: 1, name: "Test Warehouse", code: "WH" };

export const stockLocation = { id: 1, name: "WH/Stock", usage: "internal" };
export const supplierLocation = { id: 2, name: "Vendors", usage: "supplier" };

export const product = {
    id: 1,
    product_tmpl_id: 1,
    name: "Test Product",
    is_storable: true,
    uom_id: uomUnit.id,
};
export const productLot = {
    id: 2,
    name: "Test Product (Lot)",
    is_storable: true,
    tracking: "lot",
    uom_id: uomUnit.id,
};
export const productSerial = {
    id: 3,
    name: "Test Product (Serial)",
    is_storable: true,
    tracking: "serial",
    uom_id: uomUnit.id,
};

/** Defines stock's mock models, holding the data above in each test. */
export function defineStockCommon() {
    defineStockModels();
    beforeEach(() => {
        UomUom._records = [{ ...uomUnit }];
        StockWarehouse._records = [{ ...warehouse }];
        StockLocation._records = [{ ...stockLocation }, { ...supplierLocation }];
        ProductTemplate._records = [{ id: product.product_tmpl_id, name: product.name }];
        ProductProduct._records = [{ ...product }, { ...productLot }, { ...productSerial }];
    });
}

//-----------------------------------------------------------------------------
// Helpers
//-----------------------------------------------------------------------------

/** Adds a record to a mock model, with the next free id, and returns it. */
function addRecord(ModelClass, values) {
    const ids = ModelClass._records.map((record) => record.id);
    const record = { id: Math.max(0, ...ids) + 1, ...values };
    ModelClass._records = [...ModelClass._records, record];
    return record;
}

export function createProduct(name) {
    return addRecord(ProductProduct, { name, is_storable: true, uom_id: uomUnit.id });
}

export function createLocation(name) {
    return addRecord(StockLocation, { name, usage: "internal" });
}

export function createQuant(product, location, quantity, values = {}) {
    return addRecord(StockQuant, {
        product_id: product.id,
        location_id: location.id,
        quantity,
        ...values,
    });
}

export function createMove(product, srcLocation, dstLocation, values = {}) {
    return addRecord(StockMove, {
        product_id: product.id,
        uom_id: product.uom_id,
        has_tracking: product.tracking,
        location_id: srcLocation.id,
        location_dest_id: dstLocation.id,
        company_id: serverState.companies[0].id,
        ...values,
    });
}
