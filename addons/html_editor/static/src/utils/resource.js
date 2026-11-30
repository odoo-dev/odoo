export const resourceSequenceSymbol = Symbol("resourceSequence");

/**
 * Sequence marker used with `withSequence` to ensure the wrapped handler
 * runs before other handlers of the same resource.
 *
 * Intended for DOM read logic so it executes before potential DOM mutations,
 * avoiding layout thrashing.
 */
export const READ = 0;

/**
 * @template T
 * @typedef {Object} ResourceWithSequence
 * @property {T} object
 */

/**
 * @template T
 * @param {number} sequenceNumber
 * @param {T} object
 * @returns {ResourceWithSequence<T>}
 */
export function withSequence(sequenceNumber, object) {
    if (typeof sequenceNumber !== "number") {
        throw new Error(
            `sequenceNumber must be a number. Got ${sequenceNumber} (${typeof sequenceNumber}).`
        );
    }
    return {
        [resourceSequenceSymbol]: sequenceNumber,
        object,
    };
}

export function warnOfNamingConvention(
    functionName,
    resourceId,
    { prefix, suffix, targetFunction }
) {
    const styles = ["color: red;", "color: default;", "color: grey;"];
    let message = "";
    if (targetFunction) {
        message = `naming suggests the resource \`${resourceId}\` should use \`editor.${targetFunction}\`.`;
    } else if (prefix || suffix) {
        message = `resources called with \`${functionName}\` should `;
        if (prefix) {
            message += `start with "${prefix}_"${suffix ? " and " : "."}`;
        }
        if (suffix) {
            message += `end with "_${suffix}".`;
        }
    }
    console.warn(
        `%c[EDITOR]%c Warning: ${message}\n%cRegarding: \`${functionName}("${resourceId}")\``,
        ...styles
    );
}

/**
 * Return a copy of the given data, frozen along with every object it holds.
 * Throw if the data holds anything that JSON can't stringify, as collaboration
 * sends staged data as JSON.
 * Small caveats: JSON will still turn NaN and Infinity into null.
 *
 * {@link https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/JSON/stringify#description}
 *
 * @template T
 * @param {T} data
 * @returns {T}
 */
export function makeFrozenStringifyableClone(data) {
    const freeze = (value) => {
        if (typeof value === "bigint") {
            // BigInt is the only primitive JSON can't stringify.
            throw new TypeError("JSON can't stringify a BigInt.");
        }
        if (value && typeof value === "object") {
            if (!Array.isArray(value) && Object.getPrototypeOf(value) !== Object.prototype) {
                /**
                 *`structuredClone` makes plain objects of every object, except
                 * for the built-in types it copies as such (`Map`, `Set`,
                 * `Date`, typed arrays...), which JSON can't stringify.
                 *
                 * {@link https://developer.mozilla.org/en-US/docs/Web/API/Window/structuredClone}
                 */
                throw new TypeError(`JSON can't carry a ${value.constructor?.name}.`);
            }
            if (!Object.isFrozen(value)) {
                Object.freeze(value);
                for (const item of Object.values(value)) {
                    freeze(item);
                }
            }
        }
        return value;
    };
    return freeze(structuredClone(data));
}
