// ! WARNING: this module cannot depend on modules not ending with ".hoot" (except libs) !

//-----------------------------------------------------------------------------
// Global
//-----------------------------------------------------------------------------

const { Data, Modal, Tooltip } = globalThis;

//-----------------------------------------------------------------------------
// Internal
//-----------------------------------------------------------------------------

/** @type {[element: Element, key: string][]} */
const instanceKeys = [];
/** @type {(() => void)[]} */
const restoreFunctions = [];

/**
 * @param {object} target
 * @param {string[]} keys
 */
function saveMethods(target, keys) {
    for (const key of keys) {
        const method = target[key];
        restoreFunctions.push(() => (target[key] = method));
    }
}

//-----------------------------------------------------------------------------
// Exports
//-----------------------------------------------------------------------------

/**
 * Bootstrap keeps its component instances, and their listeners, in global
 * registries until they are disposed, which is rarely done explicitly (e.g. for
 * instances created by its data API, such as `data-bs-toggle` attributes). These
 * instances would otherwise retain their element, and everything it references.
 */
export function disposeBootstrapInstances() {
    for (const [element, key] of instanceKeys.splice(0)) {
        Data.get(element, key)?.dispose();
    }
}

/**
 * "@web/libs/bootstrap" extends the library each time it is executed, i.e. once per
 * test file: each extension would call, and retain, those of the previous files.
 */
export function restoreBootstrap() {
    for (const restore of restoreFunctions) {
        restore();
    }
}

//-----------------------------------------------------------------------------
// Execution
//-----------------------------------------------------------------------------

if (Data) {
    const { set } = Data;
    Data.set = function (element, key) {
        instanceKeys.push([element, key]);
        return set.apply(this, arguments);
    };
}

if (Modal) {
    saveMethods(Modal.prototype, ["_adjustDialog", "_resetAdjustments"]);
}

if (Tooltip) {
    saveMethods(Tooltip.prototype, ["show"]);
    const allowedAttributes = Tooltip.Default.allowList["*"];
    const { length } = allowedAttributes;
    restoreFunctions.push(() => allowedAttributes.splice(length));
}
