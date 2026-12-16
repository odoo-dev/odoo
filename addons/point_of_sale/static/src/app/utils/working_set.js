import { RAW_SYMBOL } from "@point_of_sale/app/models/related_models/utils";

/**
 * Keeps about `limit` records of a root model (ex: product.template, res.partner) in
 * memory. Above it, the least recently used ones are unloaded with their family
 * (one2many children and records with a cascade many2one to them), unless a record
 * outside the family references them or they were used in the last `graceMs`.
 * They stay in the local database and are loaded again on demand.
 */
export class WorkingSet {
    constructor(data, { model, limit, graceMs = 5 * 60 * 1000 }) {
        this.data = data;
        this.model = model;
        this.limit = limit;
        this.graceMs = graceMs;
        this.lastUse = new Map(); // id -> last use (ms)
        this.scheduled = false;
        this._compositionFields = {};
        this.familyModels = this.computeFamilyModels();
    }

    get records() {
        return this.data.models[this.model];
    }

    start() {
        this.records.addEventListener("create", ({ ids }) => ids.forEach((id) => this.touch(id)));
        this.scheduleUnload();
    }

    /** Marks a record as used now (displayed, scanned, loaded...). */
    touch(id) {
        if (id) {
            this.lastUse.set(id, Date.now());
            this.scheduleUnload();
        }
    }

    touchMany(records) {
        records.forEach((record) => this.touch(record?.id));
    }

    scheduleUnload() {
        if (this.scheduled || this.records.length <= this.limit * 1.2) {
            return;
        }
        this.scheduled = true;
        const run = () => {
            this.scheduled = false;
            this.unload();
        };
        if (window.requestIdleCallback) {
            requestIdleCallback(run, { timeout: 2000 });
        } else {
            setTimeout(run, 200);
        }
    }

    unload() {
        if (this.records.length <= this.limit * 1.2 || this.data.network.loading) {
            return;
        }
        const { inbound, cascadeChildren } = this.buildIndex();
        const oldestFirst = this.records
            .getAllIds()
            .sort((a, b) => (this.lastUse.get(a) || 0) - (this.lastUse.get(b) || 0));
        const now = Date.now();
        const toUnload = new Set();
        let count = this.records.length;
        for (const id of oldestFirst) {
            if (count <= this.limit || now - (this.lastUse.get(id) || 0) < this.graceMs) {
                break;
            }
            const family = this.familyOf(this.records.get(id), cascadeChildren);
            const referenced = [...family].some((record) =>
                [...(inbound.get(`${record.model.name}:${record.id}`) || [])].some(
                    (referrer) => !family.has(referrer)
                )
            );
            if (!referenced) {
                family.forEach((record) => toUnload.add(record));
                this.lastUse.delete(id);
                count--;
            }
        }
        if (toUnload.size) {
            this.data.models.unload([...toUnload]);
        }
    }

    isEvictableModel(model) {
        const opts = this.data.opts;
        return (
            model === this.model ||
            (this.data.relations[model] &&
                !opts.dynamicModels.includes(model) &&
                !(model in opts.databaseTable) &&
                !opts.prohibitedAutoLoadedModels.includes(model))
        );
    }

    /** One2many fields whose children belong to the record (inverse cascades). */
    compositionFields(model) {
        return (this._compositionFields[model] ??= Object.values(
            this.data.relations[model] || {}
        ).filter((field) => {
            if (field.type !== "one2many" || !this.isEvictableModel(field.relation)) {
                return false;
            }
            const inverse = this.data.relations[field.relation]?.[field.inverse_name];
            return !inverse?.ondelete || inverse.ondelete === "cascade";
        }));
    }

    /** Models reachable from the root through composition or cascade. */
    computeFamilyModels() {
        const models = new Set([this.model]);
        let grown = true;
        while (grown) {
            grown = false;
            for (const [model, fields] of Object.entries(this.data.relations)) {
                const targets = [
                    ...(models.has(model) ? this.compositionFields(model) : []).map(
                        (field) => field.relation
                    ),
                    ...Object.values(fields)
                        .filter(
                            (field) =>
                                field.type === "many2one" &&
                                field.ondelete === "cascade" &&
                                models.has(field.relation)
                        )
                        .map(() => model),
                ];
                for (const target of targets) {
                    if (!models.has(target) && this.isEvictableModel(target)) {
                        models.add(target);
                        grown = true;
                    }
                }
            }
        }
        return models;
    }

    /**
     * inbound: "model:id" -> records referencing it;
     * cascadeChildren: "model:id" -> records whose cascade many2one points to it.
     */
    buildIndex() {
        const inbound = new Map();
        const cascadeChildren = new Map();
        const add = (map, key, record) => {
            if (!map.has(key)) {
                map.set(key, new Set());
            }
            map.get(key).add(record);
        };
        for (const [model, fields] of Object.entries(this.data.relations)) {
            const relFields = Object.values(fields).filter(
                (field) =>
                    ["many2one", "many2many"].includes(field.type) &&
                    this.familyModels.has(field.relation)
            );
            if (!relFields.length || !this.data.models[model]?.length) {
                continue;
            }
            for (const record of this.data.models[model].getAll()) {
                for (const field of relFields) {
                    const value = record[RAW_SYMBOL][field.name];
                    const ids =
                        value instanceof Set || Array.isArray(value) ? value : value ? [value] : [];
                    for (const id of ids) {
                        const key = `${field.relation}:${id}`;
                        add(inbound, key, record);
                        if (field.type === "many2one" && field.ondelete === "cascade") {
                            add(cascadeChildren, key, record);
                        }
                    }
                }
            }
        }
        return { inbound, cascadeChildren };
    }

    familyOf(root, cascadeChildren) {
        const family = new Set();
        const stack = [root];
        while (stack.length) {
            const record = stack.pop();
            if (!record || family.has(record)) {
                continue;
            }
            family.add(record);
            for (const field of this.compositionFields(record.model.name)) {
                stack.push(...(record[field.name] || []));
            }
            stack.push(...(cascadeChildren.get(`${record.model.name}:${record.id}`) || []));
        }
        return family;
    }
}
